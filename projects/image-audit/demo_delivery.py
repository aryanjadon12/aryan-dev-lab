"""Create and audit a synthetic cutout delivery; never use real client images."""
import argparse
import csv
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = (1200, 1200)


def make_demo(folder: Path):
    """Create four originals and an intentionally incomplete three-file delivery."""
    folder.mkdir()  # Refuse to overwrite any existing folder.
    originals = folder / "originals"
    exports = folder / "exports"
    originals.mkdir()
    exports.mkdir()

    for name in ("clean", "flattened", "missing", "sliver"):
        original = Image.new("RGB", SIZE, "white")
        ImageDraw.Draw(original).ellipse((200, 200, 999, 999), fill="#467c79")
        original.save(originals / f"{name}.jpg")

    clean = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    ImageDraw.Draw(clean).ellipse((200, 200, 999, 999), fill="#467c79")
    clean.save(exports / "clean.png")
    with Image.open(originals / "flattened.jpg") as original:
        original.convert("RGBA").save(exports / "flattened.png")
    with Image.open(originals / "sliver.jpg") as original:
        sliver = original.convert("RGBA")
    sliver.putpixel((0, 0), (0, 0, 0, 0))
    sliver.save(exports / "sliver.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="A new, nonexistent output folder")
    args = parser.parse_args()
    try:
        make_demo(args.folder)
    except FileExistsError:
        parser.error("demo folder already exists; choose a new folder")

    report = args.folder / "delivery.csv"
    command = [
        sys.executable, str(Path(__file__).with_name("audit.py")),
        str(args.folder / "exports"), "--source", str(args.folder / "originals"),
        "--match-source-size", "--require-transparent-png", "--expected-count", "4",
        "--fail-on-issues", "--out", str(report),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    print(result.stdout, end="")
    print(result.stderr, end="", file=sys.stderr)
    print(f"Audit exit status: {result.returncode}")
    if not report.exists():
        return 1

    with report.open(newline="", encoding="utf-8") as handle:
        rows = {row["file"]: row["status"] for row in csv.DictReader(handle)}
    for filename, status in rows.items():
        print(f"{filename}: {status}")
    expected = {
        "clean.png": "ok", "flattened.png": "opaque",
        "missing.png": "missing", "sliver.png": "ok",
    }
    if result.returncode != 1 or rows != expected:
        print("Unexpected demo result; review the report.", file=sys.stderr)
        return 1
    print("Demo verified: the audit failed as expected. Inspect sliver.png visually.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
