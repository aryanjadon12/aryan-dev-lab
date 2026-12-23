# Image Audit

A small offline CLI for checking image batches before sending them to a client. It lists actual dimensions, file size, format, and a flag for images below a minimum width or height. Corrupt files are reported rather than stopping the batch.

## Run

Use Python 3.10+.

```sh
python -m pip install -r requirements.txt
python audit.py ./images --min-width 1080 --min-height 1080 --out audit.csv
python audit.py ./images --max-bytes 5000000 --out upload-check.csv
python -m unittest -v
```

The CSV has one row per recognized image filename, sorted by relative path. An image below either requested dimension is marked `small`. The optional `--max-bytes` flag marks readable images **larger** than the byte limit `large`; exactly at the limit is allowed. An image that fails both checks is marked `small;large`, and unreadable files remain `unreadable`. Nothing in the input folder is edited. The tool currently inspects PNG, JPEG, WebP, TIFF and BMP files. It does not claim to judge subjective visual quality.

## Practice

1. Explain why an image can have a large file size but low resolution.
2. Explain why the size check uses `>` rather than `>=`, and try adding a human-friendly megabyte input (1 MB = 1,000,000 bytes). Write a test that checks exactly at the limit.
3. Compare the output with three images you created yourself.

Development note: initial implementation and tests were generated with AI assistance for learning. 
