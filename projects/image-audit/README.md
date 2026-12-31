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
python audit.py ./exports --source ./originals --match-source-size --out size-check.csv
python audit.py ./exports --source ./originals --fail-on-issues --out final-check.csv
python audit.py ./images --exact-size 2048 2048 --fail-on-issues --out exact-check.csv
python audit.py ./images --exact-size 2048 2048 --allowed-format JPEG PNG --fail-on-issues --out listing-check.csv
python audit.py ./images --expected-count 15 --allowed-format JPEG PNG --fail-on-issues --out batch-check.csv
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

The existing per-file checks still apply and their flags combine with these delivery flags. By default, source files are only enumerated by filename. This does not verify that matching files show the same subject or compare source dimensions. Use `--require-transparent-png` as well to check actual PNG encoding and alpha. With no source folder specified, the original one-folder audit is unchanged.

### Preserve source dimensions

Add `--match-source-size` alongside `--source` when the delivery must retain the originals' width and height. The audit compares decoded, displayed dimensions after EXIF orientation is applied on both sides. A uniquely matched, readable pair with different dimensions is flagged `size-mismatch`, even if the export passes the minimum dimension checks. If the matched source cannot be decoded, the export is flagged `unreadable-source`. Missing, unexpected, ambiguous or unreadable exports are not compared. Other flags are preserved. This option is not a visual similarity or image-quality check.

### Require exact export dimensions

Use `--exact-size WIDTH HEIGHT` for a fixed canvas, such as 2048 × 2048 pixels. A readable image that differs on either axis is flagged `wrong-dimensions`; a 2200 × 2048 image is too wide even though it passes a 2048 × 2048 minimum check. Dimensions are compared after EXIF orientation. Both target values must be positive integers.

In exact-size mode, the usual 1080-pixel minimum defaults are replaced with 1 pixel so smaller exact targets can pass. Explicit `--min-width` and `--min-height` values still apply and flags can combine. With no exact-size option, the existing minimum defaults and behavior are unchanged. `--fail-on-issues` still saves the CSV before returning failure. This option checks the canvas dimensions, not product fidelity or visual quality.

### Require actual image formats

Use `--allowed-format JPEG PNG` when the delivery permits only JPEG or PNG. The format is detected by Pillow from the opened image, not guessed from the filename; an otherwise readable BMP renamed to .jpg is flagged `wrong-format`. Supported names are JPEG, PNG, WEBP, TIFF and BMP, case-insensitive. Unreadable files remain `unreadable`, and other flags can combine. Without the option, format validation is unchanged.

This check applies to files with recognized image suffixes and does not verify extension-to-format agreement (a real PNG named .jpg can pass if PNG is allowed). Use appropriate filename extensions when exporting. It does not convert images. Combine with exact dimensions and strict mode for marketplace delivery checks.

### Check the expected batch count

Use `--expected-count 15` when an agreed delivery contains exactly 15 images. The target must be a positive integer. The count includes every audited file with a recognized image suffix, even unreadable files, and excludes non-image files. When `--source` adds rows for missing exports, those extra report rows do not count as actual files.

After saving the normal per-file CSV, the CLI prints the expected and observed counts; mismatches go to standard error. In normal report-only mode a mismatch still returns 0 if the CSV was saved; with `--fail-on-issues` it returns 1. A matching count does not override per-file failures or prove that the right images were delivered. For PNG source matching use `--source` as well.

### Use the audit as a pass/fail check

By default, a successfully written CSV returns exit status `0` even if some rows are flagged. Add `--fail-on-issues` when another script needs to know whether the delivery actually passed. The CSV is always written first (unless an argument or file-writing error prevents it). With this option, exit status `1` means one or more report rows are not `ok`, the report contains no image rows, or the configured expected count does not match. Exit status `0` means a nonempty report with every row `ok` and any configured count matching. Invalid arguments still return `2` and do not create a report. Existing reports are never overwritten. The exit code checks only the configured technical requirements, not subjective visual quality.

## End-to-end delivery example

From the project directory, after installing Pillow, create a new synthetic demo folder:

```sh
python demo_delivery.py ./demo
```

Choose a nonexistent folder name each time; the demo will not overwrite existing directories. It creates four 1200 × 1200 JPEG originals and three PNG exports, then runs the real audit CLI with source matching, source dimensions, transparency, count and strict mode. No client images are used.

Expected report:

| Export | Status | Explanation |
| --- | --- | --- |
| clean.png | ok | Colored shape on a transparent canvas. |
| flattened.png | opaque | Alpha is 255 everywhere. |
| missing.png | missing | No corresponding export exists. |
| sliver.png | ok | One transparent pixel, although the rest of the background remains. |

The audit reports three actual exports, four CSV rows, a count mismatch and two flagged rows; the audit exit status is 1. The **demo script** returns 0 if that intentionally failing result is reproduced correctly. Open `demo/delivery.csv` and compare the images on light and dark backgrounds. The one-pixel example shows why alpha extrema alone cannot prove that a background was correctly removed. Manual edge and background inspection is still necessary.

To rerun only the audit against the same fixtures, choose a fresh CSV filename:

```sh
python audit.py ./demo/exports --source ./demo/originals --match-source-size --require-transparent-png --expected-count 4 --fail-on-issues --out ./demo/recheck.csv
```

## Practice

1. Explain why an image can have a large file size but low resolution.
2. Explain why the size check uses `>` rather than `>=`, and try adding a human-friendly megabyte input (1 MB = 1,000,000 bytes). Write a test that checks exactly at the limit.
3. Predict the status of a fully opaque RGBA image, a solid subject on a transparent canvas, and a completely transparent PNG. Explain why having an alpha channel is not sufficient.
4. Explain why two folders can have the same number of images but still be an incomplete delivery. Try comparing relative paths using sets; why would comparing only the filename stem be unsafe?
5. Explain why a 1200 × 1200 export can pass a 1080 × 1080 minimum but fail against a 2000 × 1500 source. Then try the dimension check on a synthetic image pair.
6. Explain why successfully saving a CSV is not the same as passing a delivery check. Try a strict run with an expected export missing, then open the report even though the exit status is `1`.
7. Which of 2048 × 2048, 2200 × 2048 and 2048 × 2047 passes a minimum of 2048 on both axes but fails an exact-size requirement? Predict the report statuses before running the command.
8. Save a BMP, rename it to .jpg, and predict the report with and without `--allowed-format JPEG PNG`. Why does renaming not convert the image?
9. An order requires 15 images; all 14 delivered images are valid. Predict the strict exit code with and without the expected-count option. In C, use a loop over `int ok[] = {1, 1, 0}` to count passing files and explain why having all three files is not enough.
10. Before running the delivery demo, predict why four CSV rows can represent only three actual exports, and why a single transparent pixel can pass the alpha check. Verify your prediction.
11. Compare the output with three images you created yourself.

Development note: implementation, improvements and tests have been developed with AI assistance for learning.
