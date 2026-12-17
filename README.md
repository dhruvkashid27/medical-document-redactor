# Medical redaction benchmark

A local Python CLI for reviewing and covering text burned into a single medical PNG or a multi-page PDF. Use `scan` to inspect the regions the program found, then `redact` to write an image with solid black boxes over the regions it marks sensitive.

## Public report benchmark

Run `python benchmark_pib.py` after installing the optional dependencies in [setup.md](setup.md). The pilot uses two public synthetic reports, one MRI and one CT, each in clean and degraded versions. It compares RapidOCR transcription, Phileas and Presidio span recognition, and black-box coverage of the labeled regions in PNG and PDF outputs. See [the recorded pilot scores](pilot-results.json).

### Try the synthetic example

After [setting up the project](setup.md), run these commands in the cloned repository with its virtual environment active:

```shell
redactor scan demo.png -o review-scan.png
redactor redact demo.png -o review-redacted.png
```

| Input | Scan preview | Redacted image |
| --- | --- | --- |
| ![Synthetic input with fictional identifiers and a CHEST PA label](demo.png) | ![Red outlines around identifiers and a green outline around CHEST PA](demo-scan.png) | ![Identifiers covered by black boxes with CHEST PA still visible](demo-redacted.png) |

The hollow outlines leave text readable. Green means a detected region matched a known view label. Red means the region will be covered, including text the system could not confidently recognize. In this example, the name, email and record number are covered while `CHEST PA` is preserved.

### Using your own PNG

By default, the commands write `<stem>-scan.png` and `<stem>-redacted.png` beside the input. Use `-o` to choose a fresh filename. For an identifier OCR missed, add a rectangle in pixel coordinates. Apply the same box to both commands if you want to preview the final mask.

```shell
redactor scan input.png --box 12 18 250 60
redactor redact input.png --box 12 18 250 60
```

**Review every output before sharing.** A debug scan still contains the original visible text. OCR can miss small or rotated lettering, handwriting and codes. Passing the synthetic tests does not establish that a patient image is anonymous.

### Multi-page PDF
```shell
redactor scan study.pdf
redactor redact study.pdf
```

Each output is a single image-only PDF. Review the scan locally because the text remains visible there. Rasterization uses 144 DPI and preserves displayed page sizes and order. A page without any detected text stops the run for review. To cover a missed region on page 2, add `--page-box 2 LEFT TOP RIGHT BOTTOM` in rendered pixels (two pixels per PDF point). A plain `--box` applies to every page. Existing output files are protected.

 See [setup and verification](setup.md) and [architecture and classification rules](architecture.md).

