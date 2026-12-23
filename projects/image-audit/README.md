# Image Audit

A small offline CLI for checking image batches before sending them to a client. It lists actual dimensions, file size, format, and a flag for images below a minimum width or height. Corrupt files are reported rather than stopping the batch.

## Run

Use Python 3.10+.

```sh
python -m pip install -r requirements.txt
python audit.py ./images --min-width 1080 --min-height 1080 --out audit.csv
python -m unittest -v
```

The CSV has one row per recognized image filename, sorted by relative path. An image below either requested dimension is marked `small`; unreadable images are marked `unreadable`. Nothing in the input folder is edited. The tool currently inspects PNG, JPEG, WebP, TIFF and BMP files. It does not claim to judge subjective visual quality.

## Practice

1. Explain why an image can have a large file size but low resolution.
2. Add a command-line option to flag files over a maximum megabyte size, then add a test for the boundary.
3. Compare the output with three images you created yourself.

Development note: initial implementation and tests were generated with AI assistance for learning. 
