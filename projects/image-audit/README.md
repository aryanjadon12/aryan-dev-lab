# Image Audit

A small offline CLI for checking image batches before sending them to a client. It lists actual dimensions, file size, format, and flags for images outside configured delivery requirements. Corrupt files are reported rather than stopping the batch.

## Run

Use Python 3.10+.

```sh
python -m pip install -r requirements.txt
python audit.py ./images --min-width 1080 --min-height 1080 --out audit.csv
python audit.py ./images --max-bytes 5000000 --out upload-check.csv
python audit.py ./exports --require-transparent-png --out cutout-check.csv
python audit.py ./exports --source ./originals --require-transparent-png --out delivery-check.csv
python -m unittest -v
```

By default, the CSV has one row per recognized image filename, sorted by relative path. An image below either requested dimension is marked `small`. The optional `--max-bytes` flag marks readable images **larger** than the byte limit `large`; exactly at the limit is allowed. An image that fails both checks is marked `small;large`, and unreadable files are marked `unreadable`. Nothing in the input folder is edited. The tool currently inspects PNG, JPEG, WebP, TIFF and BMP files. It does not claim to judge subjective visual quality.

### Transparent-background delivery

Use `--require-transparent-png` for export folders where every image should be a cutout PNG. The filename must end in `.png` (case-insensitive) and the actual decoded format must be PNG; otherwise the status includes `not-png`. An image is marked `opaque` when every alpha value is 255, or `empty` when every alpha value is 0. To pass this check, it must have at least one nonopaque pixel and at least one visible pixel. Indexed PNG transparency is supported too. These flags can combine with the size and dimension flags. Without this option the existing behavior is unchanged. For animated images, the audit examines the initially decoded frame only.

The alpha check can detect flattened or entirely invisible exports, but does not prove that a background is correctly removed, edges are clean, dimensions match a source, or colors are accurate. Visually inspect deliverables as well.

### Complete delivery checks

For a PNG delivery, use `--source ./originals` to compare the export folder with the original image filenames. The source and export directories must be separate and cannot contain one another. For every recognized image in the source folder, the tool expects the same relative name, with its extension replaced by lowercase `.png` (names and directory paths are compared exactly). For example, `hat/front.jpg` must become `hat/front.png`.

- `missing`: an expected PNG has no matching export. Its report row has empty size, format and dimensions.
- `unexpected`: an audited export has no corresponding expected filename.
- `ambiguous-source`: multiple originals, such as `front.jpg` and `front.webp`, map to the same expected export. Resolve the naming before delivery rather than guessing which file to use.

The existing per-file checks still apply and their flags combine with these delivery flags. Source files are only enumerated by filename; this option does not decode them, verify that matching files show the same subject, or compare source dimensions. Use `--require-transparent-png` as well to check actual PNG encoding and alpha. With no source folder specified, the original one-folder audit is unchanged.

## Practice

1. Explain why an image can have a large file size but low resolution.
2. Explain why the size check uses `>` rather than `>=`, and try adding a human-friendly megabyte input (1 MB = 1,000,000 bytes). Write a test that checks exactly at the limit.
3. Predict the status of a fully opaque RGBA image, a solid subject on a transparent canvas, and a completely transparent PNG. Explain why having an alpha channel is not sufficient.
4. Explain why two folders can have the same number of images but still be an incomplete delivery. Try comparing relative paths using sets; why would comparing only the filename stem be unsafe?
5. Compare the output with three images you created yourself.

Development note: implementation, improvements and tests have been developed with AI assistance for learning. 
