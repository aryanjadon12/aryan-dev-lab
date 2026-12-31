import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from audit import compare_delivery, inspect_images


class ImageAuditTests(unittest.TestCase):
    def test_dimensions_corrupt_files_and_sort_order(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (120, 100)).save(root / "a.png")
            Image.new("RGB", (40, 100)).save(root / "b.jpg")
            (root / "c.png").write_bytes(b"not a PNG")
            (root / "ignore.txt").write_text("not an image")
            rows = list(inspect_images(root, 100, 100))
            self.assertEqual([r["file"] for r in rows], ["a.png", "b.jpg", "c.png"])
            self.assertEqual([r["status"] for r in rows], ["ok", "small", "unreadable"])
            self.assertEqual((rows[0]["width"], rows[0]["height"]), (120, 100))

    def test_max_bytes_boundary_and_combined_flags(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "sample.png"
            Image.new("RGB", (32, 32)).save(path)
            size = path.stat().st_size
            self.assertEqual(next(inspect_images(root, 32, 32, size))["status"], "ok")
            self.assertEqual(next(inspect_images(root, 32, 32, size - 1))["status"], "large")
            self.assertEqual(next(inspect_images(root, 33, 32, size - 1))["status"],
                             "small;large")
            self.assertEqual(next(inspect_images(root, 33, 32))["status"], "small")

    def test_cli_size_limit_and_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (32, 32)).save(root / "sample.png")
            report = root / "audit.csv"
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(root), "--min-width", "32", "--min-height", "32",
                       "--out", str(report), "--max-bytes"]
            invalid = subprocess.run(command + ["0"], capture_output=True, text=True)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertFalse(report.exists())
            subprocess.run(command + ["1"], check=True, capture_output=True)
            with report.open(newline="", encoding="utf-8") as handle:
                self.assertEqual(next(csv.DictReader(handle))["status"], "large")

    def test_transparent_png_checks_and_default_behavior(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (32, 32)).save(root / "rgb.png")
            Image.new("RGBA", (32, 32), (0, 0, 0, 255)).save(root / "opaque.png")
            cutout = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
            cutout.paste((255, 100, 0, 255), (8, 8, 24, 24))
            cutout.save(root / "cutout.PNG")
            Image.new("RGBA", (32, 32), (0, 0, 0, 0)).save(root / "empty.png")
            Image.new("RGB", (32, 32)).save(root / "wrong.png", format="JPEG")
            cutout.save(root / "wrong.jpg", format="PNG")
            Image.new("RGB", (32, 32)).save(root / "normal.jpg")
            (root / "corrupt.png").write_bytes(b"invalid")
            rows = list(inspect_images(root, 32, 32, require_transparent_png=True))
            self.assertEqual({r["file"]: r["status"] for r in rows}, {
                "rgb.png": "opaque", "opaque.png": "opaque", "cutout.PNG": "ok",
                "empty.png": "empty", "wrong.png": "not-png",
                "wrong.jpg": "not-png", "normal.jpg": "not-png",
                "corrupt.png": "unreadable",
            })
            default = {r["file"]: r["status"] for r in inspect_images(root, 32, 32)}
            self.assertEqual(default["rgb.png"], "ok")
            self.assertEqual(default["empty.png"], "ok")
            self.assertEqual(default["normal.jpg"], "ok")
            self.assertEqual(next(r["status"] for r in
                                  inspect_images(root, 33, 32, 1, True)
                                  if r["file"] == "rgb.png"), "small;large;opaque")

    def test_indexed_png_transparency(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            palette = Image.new("P", (32, 32), 0)
            palette.putpalette([0, 0, 0, 255, 0, 0] + [0] * 762)
            palette.paste(1, (8, 8, 24, 24))
            palette.save(root / "palette.png", transparency=0)
            row = next(inspect_images(root, 32, 32, require_transparent_png=True))
            self.assertEqual(row["status"], "ok")

    def test_cli_transparency_flag(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (32, 32)).save(root / "flat.png")
            report = root / "audit.csv"
            subprocess.run([sys.executable, str(Path(__file__).with_name("audit.py")),
                            str(root), "--min-width", "32", "--min-height", "32",
                            "--require-transparent-png", "--out", str(report)],
                           check=True, capture_output=True)
            with report.open(newline="", encoding="utf-8") as handle:
                self.assertEqual(next(csv.DictReader(handle))["status"], "opaque")

    def test_equal_counts_do_not_mean_matching_delivery(self):
        with tempfile.TemporaryDirectory() as temp:
            source, exports = Path(temp) / "source", Path(temp) / "exports"
            for root in (source, exports):
                (root / "hat").mkdir(parents=True)
            (source / "shirt").mkdir()
            Image.new("RGB", (32, 32)).save(source / "hat/front.jpg")
            Image.new("RGB", (32, 32)).save(source / "shirt/front.jpg")
            Image.new("RGB", (32, 32)).save(exports / "hat/front.png")
            Image.new("RGB", (32, 32)).save(exports / "extra.png")
            rows = list(compare_delivery(source, inspect_images(exports, 32, 32)))
            self.assertEqual([(r["file"], r["status"]) for r in rows], [
                ("extra.png", "unexpected"), ("hat/front.png", "ok"),
                ("shirt/front.png", "missing"),
            ])
            self.assertEqual(rows[-1]["width"], "")

    def test_delivery_exact_match_and_ambiguous_source(self):
        with tempfile.TemporaryDirectory() as temp:
            source, exports = Path(temp) / "source", Path(temp) / "exports"
            source.mkdir()
            exports.mkdir()
            Image.new("RGB", (32, 32)).save(source / "front.jpg")
            Image.new("RGB", (32, 32)).save(exports / "front.png")
            row = next(compare_delivery(source, inspect_images(exports, 32, 32)))
            self.assertEqual(row["status"], "ok")
            Image.new("RGB", (32, 32)).save(source / "front.bmp")
            row = next(compare_delivery(source, inspect_images(exports, 32, 32, 1)))
            self.assertEqual(row["status"], "large;ambiguous-source")
            (exports / "front.png").unlink()
            row = next(compare_delivery(source, inspect_images(exports, 32, 32)))
            self.assertEqual(row["status"], "missing;ambiguous-source")

    def test_cli_source_comparison_and_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, exports = root / "source", root / "exports"
            source.mkdir()
            exports.mkdir()
            Image.new("RGB", (32, 32)).save(source / "original.jpg")
            Image.new("RGB", (32, 32)).save(exports / "extra.png")
            report = root / "audit.csv"
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(exports), "--min-width", "32", "--min-height", "32",
                       "--out", str(report), "--source"]
            for invalid in (root / "absent", root, exports):
                self.assertNotEqual(subprocess.run(command + [str(invalid)],
                                                   capture_output=True).returncode, 0)
                self.assertFalse(report.exists())
            subprocess.run(command + [str(source)], check=True, capture_output=True)
            with report.open(newline="", encoding="utf-8") as handle:
                self.assertEqual([(r["file"], r["status"]) for r in csv.DictReader(handle)],
                                 [("extra.png", "unexpected"), ("original.png", "missing")])

    def test_source_size_matching_is_opt_in_and_combines_flags(self):
        with tempfile.TemporaryDirectory() as temp:
            source, exports = Path(temp) / "source", Path(temp) / "exports"
            source.mkdir()
            exports.mkdir()
            Image.new("RGB", (80, 60)).save(source / "matching.jpg")
            Image.new("RGB", (80, 60)).save(exports / "matching.png")
            Image.new("RGB", (80, 60)).save(source / "resized.jpg")
            Image.new("RGB", (40, 40)).save(exports / "resized.png")
            rows = list(inspect_images(exports, 32, 32))
            self.assertEqual([r["status"] for r in compare_delivery(source, rows)],
                             ["ok", "ok"])
            self.assertEqual([r["status"] for r in compare_delivery(source, rows, True)],
                             ["ok", "size-mismatch"])
            rows = list(inspect_images(exports, 50, 50))
            self.assertEqual([r["status"] for r in compare_delivery(source, rows, True)],
                             ["ok", "small;size-mismatch"])

    def test_source_size_comparison_uses_displayed_orientation(self):
        with tempfile.TemporaryDirectory() as temp:
            source, exports = Path(temp) / "source", Path(temp) / "exports"
            source.mkdir()
            exports.mkdir()
            image = Image.new("RGB", (80, 60))
            exif = image.getexif()
            exif[274] = 6  # Rotate 90 degrees clockwise when displayed.
            image.save(source / "rotated.jpg", exif=exif)
            Image.new("RGB", (60, 80)).save(exports / "rotated.png")
            row = next(compare_delivery(source, inspect_images(exports, 32, 32), True))
            self.assertEqual(row["status"], "ok")
            Image.new("RGB", (80, 60)).save(exports / "rotated.png")
            row = next(compare_delivery(source, inspect_images(exports, 32, 32), True))
            self.assertEqual(row["status"], "size-mismatch")

    def test_source_size_unreadable_and_ambiguous_pairs(self):
        with tempfile.TemporaryDirectory() as temp:
            source, exports = Path(temp) / "source", Path(temp) / "exports"
            source.mkdir()
            exports.mkdir()
            (source / "bad.jpg").write_bytes(b"invalid")
            Image.new("RGB", (32, 32)).save(exports / "bad.png")
            Image.new("RGB", (80, 60)).save(source / "ambiguous.jpg")
            Image.new("RGB", (60, 80)).save(source / "ambiguous.webp")
            Image.new("RGB", (32, 32)).save(exports / "ambiguous.png")
            Image.new("RGB", (32, 32)).save(source / "missing.jpg")
            Image.new("RGB", (32, 32)).save(exports / "extra.png")
            Image.new("RGB", (80, 60)).save(source / "corrupt.jpg")
            (exports / "corrupt.png").write_bytes(b"invalid")
            rows = compare_delivery(source, inspect_images(exports, 32, 32), True)
            self.assertEqual({r["file"]: r["status"] for r in rows}, {
                "ambiguous.png": "ambiguous-source", "bad.png": "unreadable-source",
                "corrupt.png": "unreadable", "extra.png": "unexpected", "missing.png": "missing",
            })

    def test_cli_match_source_size_requires_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, exports = root / "source", root / "exports"
            source.mkdir()
            exports.mkdir()
            Image.new("RGB", (80, 60)).save(source / "test.jpg")
            Image.new("RGB", (40, 40)).save(exports / "test.png")
            report = root / "audit.csv"
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(exports), "--min-width", "32", "--min-height", "32",
                       "--out", str(report), "--match-source-size"]
            invalid = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn("requires --source", invalid.stderr)
            self.assertFalse(report.exists())
            subprocess.run(command + ["--source", str(source)], check=True, capture_output=True)
            with report.open(newline="", encoding="utf-8") as handle:
                self.assertEqual(next(csv.DictReader(handle))["status"], "size-mismatch")

    def test_cli_csv_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (90, 90)).save(root / "square.png")
            report = root / "audit.csv"
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(root), "--min-width", "90", "--min-height", "90",
                       "--out", str(report)]
            subprocess.run(command, check=True, capture_output=True)
            with report.open(newline="", encoding="utf-8") as handle:
                row = next(csv.DictReader(handle))
                self.assertEqual(row["status"], "ok")
                self.assertEqual(row["format"], "PNG")
            before = report.read_bytes()
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual(report.read_bytes(), before)


    def test_cli_fail_on_issues_preserves_missing_export_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, exports = root / "source", root / "exports"
            source.mkdir()
            exports.mkdir()
            Image.new("RGB", (32, 32)).save(source / "present.jpg")
            Image.new("RGB", (32, 32)).save(source / "missing.jpg")
            Image.new("RGB", (32, 32)).save(exports / "present.png")
            report = root / "strict.csv"
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(exports), "--min-width", "32", "--min-height", "32",
                       "--source", str(source), "--fail-on-issues", "--out", str(report)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("1 flagged report row", result.stderr)
            with report.open(newline="", encoding="utf-8") as handle:
                self.assertEqual([(r["file"], r["status"]) for r in csv.DictReader(handle)],
                                 [("missing.png", "missing"), ("present.png", "ok")])

    def test_cli_fail_on_issues_clean_and_flagged_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (32, 32)).save(root / "sample.png")
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(root), "--min-width", "32", "--min-height", "32"]
            for name, flags, expected in (
                ("clean", ["--fail-on-issues"], 0),
                ("default", ["--max-bytes", "1"], 0),
                ("strict", ["--max-bytes", "1", "--fail-on-issues"], 1),
            ):
                with self.subTest(name=name):
                    report = root / f"{name}.csv"
                    result = subprocess.run(command + flags + ["--out", str(report)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, expected)
                    with report.open(newline="", encoding="utf-8") as handle:
                        self.assertEqual(next(csv.DictReader(handle))["status"],
                                         "ok" if name == "clean" else "large")

    def test_cli_fail_on_issues_empty_report_and_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            command = [sys.executable, str(Path(__file__).with_name("audit.py")), str(root)]
            for name, flags, expected in (
                ("empty-default", [], 0),
                ("empty-strict", ["--fail-on-issues"], 1),
                ("invalid", ["--fail-on-issues", "--min-width", "0"], 2),
            ):
                with self.subTest(name=name):
                    report = root / f"{name}.csv"
                    result = subprocess.run(command + flags + ["--out", str(report)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, expected)
                    if name == "invalid":
                        self.assertFalse(report.exists())
                    else:
                        with report.open(newline="", encoding="utf-8") as handle:
                            reader = csv.DictReader(handle)
                            self.assertEqual(list(reader), [])
                            self.assertEqual(reader.fieldnames,
                                             ["file", "width", "height", "format", "bytes", "status"])
                        if name == "empty-strict":
                            self.assertIn("no image report rows", result.stderr)

    def test_exact_dimensions_are_not_just_minimums(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for filename, size in (
                ("exact.png", (2048, 2048)),
                ("wide.png", (2200, 2048)),
                ("short.png", (2048, 2047)),
            ):
                Image.new("RGB", size).save(root / filename)
            def statuses(rows):
                return {row["file"]: row["status"] for row in rows}
            self.assertEqual(statuses(inspect_images(root, 2048, 2048)), {
                "exact.png": "ok", "wide.png": "ok", "short.png": "small",
            })
            self.assertEqual(statuses(inspect_images(root, 1, 1, exact_size=(2048, 2048))), {
                "exact.png": "ok", "wide.png": "wrong-dimensions", "short.png": "wrong-dimensions",
            })
            self.assertEqual(statuses(inspect_images(root, 2048, 2048, exact_size=(2048, 2048)))["short.png"],
                             "small;wrong-dimensions")

    def test_exact_size_uses_displayed_orientation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            image = Image.new("RGB", (80, 60))
            exif = image.getexif()
            exif[274] = 6
            image.save(root / "rotated.jpg", exif=exif)
            row = next(inspect_images(root, 1, 1, exact_size=(60, 80)))
            self.assertEqual((row["width"], row["height"], row["status"]), (60, 80, "ok"))
            row = next(inspect_images(root, 1, 1, exact_size=(80, 60)))
            self.assertEqual(row["status"], "wrong-dimensions")

    def test_cli_exact_size_and_strict_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (32, 48)).save(root / "exact.png")
            Image.new("RGB", (33, 48)).save(root / "wide.png")
            command = [sys.executable, str(Path(__file__).with_name("audit.py")), str(root)]
            cases = [
                ("legacy", [], 0, ["small", "small"]),
                ("exact", ["--exact-size", "32", "48"], 0, ["ok", "wrong-dimensions"]),
                ("strict", ["--exact-size", "32", "48", "--fail-on-issues"], 1,
                 ["ok", "wrong-dimensions"]),
                ("combined", ["--exact-size", "32", "48", "--min-width", "34"], 0,
                 ["small", "small;wrong-dimensions"]),
            ]
            for name, flags, expected, statuses in cases:
                with self.subTest(name=name):
                    report = root / f"{name}.csv"
                    result = subprocess.run(command + flags + ["--out", str(report)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, expected)
                    with report.open(newline="", encoding="utf-8") as handle:
                        self.assertEqual([r["status"] for r in csv.DictReader(handle)], statuses)
            (root / "wide.png").unlink()
            result = subprocess.run(command + ["--exact-size", "32", "48", "--fail-on-issues",
                                               "--out", str(root / "clean.csv")],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)

    def test_cli_exact_size_rejects_invalid_dimensions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = root / "audit.csv"
            command = [sys.executable, str(Path(__file__).with_name("audit.py")), str(root),
                       "--out", str(report), "--exact-size"]
            for dimensions in (["0", "48"], ["32", "-1"], ["32"], ["foo", "48"]):
                with self.subTest(dimensions=dimensions):
                    result = subprocess.run(command + dimensions, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertFalse(report.exists())

    def test_allowed_formats_use_decoded_content(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            image = Image.new("RGB", (32, 32))
            image.save(root / "photo.jpg", format="JPEG")
            image.save(root / "photo.png", format="PNG")
            image.save(root / "fake.jpg", format="BMP")
            image.save(root / "renamed.jpg", format="PNG")
            (root / "corrupt.jpg").write_bytes(b"invalid")
            rows = {r["file"]: r for r in inspect_images(
                root, 1, 1, allowed_formats={"JPEG", "PNG"})}
            self.assertEqual({name: r["status"] for name, r in rows.items()}, {
                "corrupt.jpg": "unreadable", "fake.jpg": "wrong-format",
                "photo.jpg": "ok", "photo.png": "ok", "renamed.jpg": "ok",
            })
            self.assertEqual(rows["fake.jpg"]["format"], "BMP")
            self.assertEqual(rows["renamed.jpg"]["format"], "PNG")
            default = {r["file"]: r["status"] for r in inspect_images(root, 1, 1)}
            self.assertEqual(default["fake.jpg"], "ok")
            combined = {r["file"]: r["status"] for r in inspect_images(
                root, 33, 1, allowed_formats={"PNG"})}
            self.assertEqual(combined["photo.jpg"], "small;wrong-format")

    def test_cli_allowed_formats_and_strict_reports(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Image.new("RGB", (32, 32)).save(root / "fake.jpg", format="BMP")
            Image.new("RGB", (32, 32)).save(root / "real.png")
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(root), "--exact-size", "32", "32", "--fail-on-issues"]
            for name, flags, exit_code, statuses in (
                ("default", [], 0, ["ok", "ok"]),
                ("restricted", ["--allowed-format", "jpeg", "png"], 1,
                 ["wrong-format", "ok"]),
                ("both", ["--allowed-format", "BMP", "PNG"], 0, ["ok", "ok"]),
            ):
                with self.subTest(name=name):
                    report = root / f"{name}.csv"
                    result = subprocess.run(command + flags + ["--out", str(report)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, exit_code)
                    with report.open(newline="", encoding="utf-8") as handle:
                        self.assertEqual([r["status"] for r in csv.DictReader(handle)], statuses)

    def test_cli_allowed_formats_rejects_invalid_or_missing_values(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = root / "audit.csv"
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(root), "--out", str(report), "--allowed-format"]
            for values in ([], ["GIF"], ["JPEG", "invalid"]):
                with self.subTest(values=values):
                    result = subprocess.run(command + values, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertFalse(report.exists())

    def test_cli_expected_count_boundary_and_default(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            image = Image.new("RGB", (32, 32))
            for i in range(15):
                image.save(root / f"{i:02}.jpg")
            (root / "notes.txt").write_text("not an image")
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(root), "--exact-size", "32", "32"]
            for name, expected, strict, exit_code in (
                ("exact", 15, True, 0),
                ("too-few", 16, True, 1),
                ("too-many", 14, True, 1),
                ("report-only", 16, False, 0),
                ("default", None, True, 0),
            ):
                with self.subTest(name=name):
                    flags = [] if expected is None else ["--expected-count", str(expected)]
                    if strict:
                        flags.append("--fail-on-issues")
                    report = root / f"{name}.csv"
                    result = subprocess.run(command + flags + ["--out", str(report)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, exit_code)
                    if expected is not None:
                        output = result.stdout if expected == 15 else result.stderr
                        self.assertIn(f"Expected {expected} image files; found 15.", output)
                    else:
                        self.assertNotIn("Expected", result.stdout + result.stderr)
                    with report.open(newline="", encoding="utf-8") as handle:
                        rows = list(csv.DictReader(handle))
                    self.assertEqual(len(rows), 15)
                    self.assertTrue(all(row["status"] == "ok" for row in rows))

    def test_cli_expected_count_does_not_replace_quality_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for i in range(14):
                Image.new("RGB", (32, 32)).save(root / f"{i:02}.jpg")
            (root / "bad.jpg").write_bytes(b"invalid")
            report = root / "audit.csv"
            result = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("audit.py")),
                 str(root), "--exact-size", "32", "32", "--expected-count", "15",
                 "--fail-on-issues", "--out", str(report)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Count matches: Expected 15 image files; found 15.", result.stdout)
            self.assertIn("1 flagged report row", result.stderr)
            with report.open(newline="", encoding="utf-8") as handle:
                self.assertEqual([r["status"] for r in csv.DictReader(handle)],
                                 ["ok"] * 14 + ["unreadable"])

    def test_cli_expected_count_counts_exports_not_missing_report_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, exports = root / "source", root / "exports"
            source.mkdir()
            exports.mkdir()
            for name in ("a", "b"):
                Image.new("RGB", (32, 32)).save(source / f"{name}.jpg")
            Image.new("RGB", (32, 32)).save(exports / "a.png")
            report = root / "audit.csv"
            result = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("audit.py")),
                 str(exports), "--source", str(source), "--exact-size", "32", "32",
                 "--expected-count", "2", "--fail-on-issues", "--out", str(report)],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Expected 2 image files; found 1.", result.stderr)
            with report.open(newline="", encoding="utf-8") as handle:
                self.assertEqual([row["status"] for row in csv.DictReader(handle)],
                                 ["ok", "missing"])

    def test_cli_expected_count_validates_positive_integer(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = root / "audit.csv"
            command = [sys.executable, str(Path(__file__).with_name("audit.py")),
                       str(root), "--out", str(report), "--expected-count"]
            for value in ("0", "-1", "1.5", "abc"):
                with self.subTest(value=value):
                    result = subprocess.run(command + [value], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertFalse(report.exists())

    def test_delivery_demo_reports_expected_failure_without_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "demo"
            command = [sys.executable, str(Path(__file__).with_name("demo_delivery.py")),
                       str(folder)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Audit exit status: 1", result.stdout)
            self.assertIn("Expected 4 image files; found 3.", result.stderr)
            self.assertEqual(len(list((folder / "exports").glob("*.png"))), 3)
            report = folder / "delivery.csv"
            with report.open(newline="", encoding="utf-8") as handle:
                self.assertEqual({row["file"]: row["status"] for row in csv.DictReader(handle)},
                                 {"clean.png": "ok", "flattened.png": "opaque",
                                  "missing.png": "missing", "sliver.png": "ok"})
            before = report.read_bytes()
            repeated = subprocess.run(command, capture_output=True)
            self.assertEqual(repeated.returncode, 2)
            self.assertEqual(report.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
