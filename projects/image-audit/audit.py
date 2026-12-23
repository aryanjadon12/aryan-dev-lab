"""Inspect image batches without changing the input files."""
import argparse
import csv
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tiff", ".tif", ".bmp"}
FIELDS = ("file", "width", "height", "format", "bytes", "status")


def inspect_images(root: Path, min_width: int, min_height: int):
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
                row.update(width=width, height=height,
                           status="ok" if width >= min_width and height >= min_height else "small")
        except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
            pass
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--min-width", type=int, default=1080)
    parser.add_argument("--min-height", type=int, default=1080)
    parser.add_argument("--out", type=Path, default=Path("audit.csv"))
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.error("directory must exist")
    if min(args.min_width, args.min_height) < 1:
        parser.error("minimum dimensions must be positive")
    if args.out.suffix.lower() != ".csv":
        parser.error("output must be a CSV file")
    rows = list(inspect_images(args.directory, args.min_width, args.min_height))
    # Exclusive creation prevents overwriting any existing file.
    try:
        with args.out.open("x", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    except FileExistsError:
        parser.error("output already exists; choose another filename")
    print(f"Checked {len(rows)} images. Report: {args.out}")


if __name__ == "__main__":
    main()
