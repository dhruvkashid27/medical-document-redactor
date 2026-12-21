# Medical redaction benchmark

Review and mask visible text in PNG images and PDFs. Start with the [benchmark report](docs/benchmark.md) or inspect the synthetic MRI example.

## Where did redacted.pdf come from?

[Input](data/input.pdf) · [Verification](data/verify.pdf) · [Redacted output](data/redacted.pdf)

The original GitHub PDFs match the local pilot files byte for byte. The runner took page 1 of sample_0003_mri_us_male.pdf from [Paint It, Black](https://huggingface.co/datasets/disi-unibo-nlp/paint-it-black), default configuration, base split, zero-based row 0. It placed the supplied image on a PDF page at 144 DPI. The resulting input.pdf is a raster reconstruction. The conservative redactor processed that PDF and rebuilt it from masked pixels.

**Verification files expose the original text.** Red means mask, green means retain a recognized view label. The MRI has 34 red regions, including clinical narrative. The [synthetic PNG example rendered as a PDF](data/demo-verify.pdf) shows both colors. Numbers link boxes to a reason. Phileas matches are diagnostic and can misclassify text. Other reasons identify uncertain OCR, a default mask, a view label or a manual box.

## Run from the repository root

~~~shell
python -m pip install -e .
python -m unittest discover -s tests -v
redactor verify data/input.pdf -o my-review.pdf
redactor redact data/input.pdf -o my-output.pdf
~~~

Always run redact on the original input. A verification PDF includes a sidebar and must stay separate.

## REST API

The CLI and [REST adapter](medical_redaction/api.py) call the same [Python package](medical_redaction/). A desktop or web client can send raw bytes to a server running the adapter. The server runs OCR and returns bytes in the original format. This local development server binds to loopback.

~~~shell
python -m medical_redaction.api
~~~

Open http://127.0.0.1:8000/ for the included browser client. Choose a file and an action, then download the result. The browser sends the input to the same host that serves the page.

For a command-line client on Windows run

~~~shell
curl.exe -f -H "Content-Type: application/pdf" --data-binary "@data/input.pdf" http://127.0.0.1:8000/v1/verify -o api-review.pdf
~~~

POST /v1/redact and /v1/scan accept application/pdf or image/png. POST /v1/verify accepts PDF only. Limit requests to 10 MiB. Use synthetic samples locally. Remote deployment needs authenticated access, TLS, resource limits on decoded inputs, isolated workers and a reviewed data handling policy. The included browser client runs against the server you start.

## Project layout

- medical_redaction/ contains the OCR and PDF library, CLI and REST adapter.
- benchmarks/ contains the optional pilot, dependencies and public sample check.
- data/ contains synthetic examples and recorded [scores](data/summary.json).
- docs/ contains [setup](docs/setup.md), [architecture](docs/architecture.md) and [results](docs/benchmark.md).
- tests/ covers redaction, CLI and API behavior.

### Try the synthetic example

After [setting up the project](docs/setup.md), run these commands in the cloned repository with its virtual environment active:

```shell
redactor scan data/demo.png -o review-scan.png
redactor redact data/demo.png -o review-redacted.png
```

| Input | Scan preview | Redacted image |
| --- | --- | --- |
| ![Synthetic input with fictional identifiers and a CHEST PA label](data/demo.png) | ![Red outlines around identifiers and a green outline around CHEST PA](data/demo-scan.png) | ![Identifiers covered by black boxes with CHEST PA still visible](data/demo-redacted.png) |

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

 See [setup and verification](docs/setup.md) and [architecture and classification rules](docs/architecture.md).

