"""Inspect image batches without changing the input files."""
import argparse
import csv
import sys
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tiff", ".tif", ".bmp"}
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP", "TIFF", "BMP")
FIELDS = ("file", "width", "height", "format", "bytes", "status")


def inspect_images(root: Path, min_width: int, min_height: int, max_bytes: int | None = None,
                   require_transparent_png: bool = False,
                   exact_size: tuple[int, int] | None = None,
                   allowed_formats: set[str] | None = None):
    """Yield a report row for each image, including unreadable files."""
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            continue
        row = dict(file=path.relative_to(root).as_posix(), width="", height="",
                   format="", bytes="", status="unreadable")
        try:
            row["bytes"] = path.stat().st_size
            with Image.open(path) as original:
                row["format"] = original.format or ""
                image = ImageOps.exif_transpose(original)
                image.load()
                width, height = image.size
                flags = []
                if width < min_width or height < min_height:
                    flags.append("small")
                if exact_size is not None and (width, height) != exact_size:
                    flags.append("wrong-dimensions")
                if max_bytes is not None and row["bytes"] > max_bytes:
                    flags.append("large")
                if allowed_formats is not None and row["format"] not in allowed_formats:
                    flags.append("wrong-format")
                if require_transparent_png:
                    if path.suffix.lower() != ".png" or original.format != "PNG":
                        flags.append("not-png")
                    else:
                        # RGBA conversion also handles palette and tRNS transparency.
                        low, high = image.convert("RGBA").getchannel("A").getextrema()
                        if high == 0:
                            flags.append("empty")
                        elif low == 255:
                            flags.append("opaque")
                row.update(width=width, height=height, status=";".join(flags) or "ok")
        except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
            pass
        yield row


def compare_delivery(source_root: Path, rows, match_source_size: bool = False):
    """Match expected PNG filenames and optionally compare displayed source dimensions."""
    expected = {}
    for path in sorted(source_root.rglob("*")):
        if path.is_file() and path.suffix.lower() in EXTENSIONS:
            name = path.relative_to(source_root).with_suffix(".png").as_posix()
            expected.setdefault(name, []).append(path)

    observed = {row["file"]: dict(row) for row in rows}
    for name in sorted(expected.keys() | observed.keys()):
        flags = []
        if name in observed:
            row = observed[name]
            if row["status"] != "ok":
                flags.extend(row["status"].split(";"))
            if name not in expected:
                flags.append("unexpected")
        else:
            row = dict(file=name, width="", height="", format="", bytes="")
            flags.append("missing")
        sources = expected.get(name, [])
        if len(sources) > 1:
            flags.append("ambiguous-source")
        elif match_source_size and sources and name in observed and "unreadable" not in flags:
            try:
                with Image.open(sources[0]) as original:
                    source = ImageOps.exif_transpose(original)
                    source.load()
                    if source.size != (row["width"], row["height"]):
                        flags.append("size-mismatch")
            except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
                flags.append("unreadable-source")
        row["status"] = ";".join(flags) or "ok"
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--min-width", type=int, help="Minimum width (default 1080 unless exact size is set)")
    parser.add_argument("--min-height", type=int, help="Minimum height (default 1080 unless exact size is set)")
    parser.add_argument("--exact-size", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"),
                        help="Require these exact displayed pixel dimensions")
    parser.add_argument("--max-bytes", type=int, help="Flag readable images larger than this byte limit")
    parser.add_argument("--allowed-format", nargs="+", type=str.upper, choices=ALLOWED_FORMATS,
                        help="Require one of these actual decoded formats (not filename extensions)")
    parser.add_argument("--require-transparent-png", action="store_true",
                        help="Flag non-PNG, fully opaque or fully transparent images")
    parser.add_argument("--source", type=Path,
                        help="Compare exports with the PNG filenames expected from this source folder")
    parser.add_argument("--match-source-size", action="store_true",
                        help="Compare displayed dimensions with each uniquely matched source (requires --source)")
    parser.add_argument("--expected-count", type=int,
                        help="Require this many audited image files in the export folder")
    parser.add_argument("--fail-on-issues", action="store_true",
                        help="Exit 1 after writing the report for flagged rows, an empty report or count mismatch")
    parser.add_argument("--out", type=Path, default=Path("audit.csv"))
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.error("directory must exist")
    if args.match_source_size and args.source is None:
        parser.error("--match-source-size requires --source")
    if args.source is not None:
        if not args.source.is_dir():
            parser.error("source directory must exist")
        source, delivery = args.source.resolve(), args.directory.resolve()
        if source == delivery or source in delivery.parents or delivery in source.parents:
            parser.error("source and export directories must be separate and non-overlapping")
    exact_size = tuple(args.exact_size) if args.exact_size is not None else None
    if exact_size is not None and min(exact_size) < 1:
        parser.error("exact dimensions must be positive")
    default_minimum = 1 if exact_size is not None else 1080
    min_width = args.min_width if args.min_width is not None else default_minimum
    min_height = args.min_height if args.min_height is not None else default_minimum
    if min(min_width, min_height) < 1:
        parser.error("minimum dimensions must be positive")
    if args.max_bytes is not None and args.max_bytes < 1:
        parser.error("maximum file size must be positive")
    if args.expected_count is not None and args.expected_count < 1:
        parser.error("expected count must be positive")
    if args.out.suffix.lower() != ".csv":
        parser.error("output must be a CSV file")
    allowed_formats = set(args.allowed_format) if args.allowed_format is not None else None
    rows = list(inspect_images(args.directory, min_width, min_height, args.max_bytes,
                               args.require_transparent_png, exact_size, allowed_formats))
    export_count = len(rows)
    if args.source is not None:
        rows = list(compare_delivery(args.source, rows, args.match_source_size))
    # Exclusive creation prevents overwriting any existing file.
    try:
        with args.out.open("x", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    except FileExistsError:
        parser.error("output already exists; choose another filename")
    if args.source is not None:
        print(f"Checked {export_count} exports; {len(rows)} report rows. Report: {args.out}")
    else:
        print(f"Checked {len(rows)} images. Report: {args.out}")
    count_mismatch = args.expected_count is not None and export_count != args.expected_count
    if args.expected_count is not None:
        message = f"Expected {args.expected_count} image files; found {export_count}."
        if count_mismatch:
            print(f"Count mismatch: {message}", file=sys.stderr)
        else:
            print(f"Count matches: {message}")
    if args.fail_on_issues:
        flagged_count = sum(row["status"] != "ok" for row in rows)
        if not rows:
            print("Audit failed: no image report rows.", file=sys.stderr)
            return 1
        if flagged_count:
            print(f"Audit failed: {flagged_count} flagged report row(s).", file=sys.stderr)
            return 1
        if count_mismatch:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
