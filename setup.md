# Setup and verification

Use a fresh clone to reproduce the published example. Install Git and 64-bit CPython 3.12 first. Although the project declares Python 3.10 or newer, its pinned RapidOCR 1.4.4 dependency requires Python below 3.13. Python 3.12 on Windows is the configuration used for verification. Other platforms need compatible OpenCV and ONNX Runtime packages.

```shell
git clone https://github.com/dhruvkashid27/medical-redaction-benchmark.git
cd medical-redaction-benchmark
```

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install .
.\.venv\Scripts\redactor scan demo.png -o review-scan.png
.\.venv\Scripts\redactor redact demo.png -o review-redacted.png
.\.venv\Scripts\python -m unittest -v
```

To use the short `redactor` command in PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1`. The commands above also work without activation. In VS Code, open the clone as a folder and select its `.venv` using **Python: Select Interpreter**.

### Linux or macOS

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install .
redactor scan demo.png -o review-scan.png
redactor redact demo.png -o review-redacted.png
python -m unittest -v
```

Installation downloads dependencies and installs the `redactor` command. Image processing runs locally using the OCR models packaged with RapidOCR. For a development checkout, install with `python -m pip install -e .` to pick up edits without reinstalling. The dependencies are listed in [requirements.txt](requirements.txt). Some versions are ranges or unpinned, so a later install can resolve different versions.

### Check the result

The PNG and PDF unit tests should pass. Compare the two generated files with `demo-scan.png` and `demo-redacted.png` in the clone. The name, email and record number should be outlined in red or covered in black. The view label should stay readable. Start with new output names on repeat runs because the CLI refuses to overwrite files.

If Python reports a missing `cv2`, run the install and test commands with the same virtual-environment interpreter. If the CLI reports that it found no text, inspect the image and supply a manual `--box` for each region that needs covering.

PDF commands use PyMuPDF, installed with the project dependencies. Run `redactor scan study.pdf` and `redactor redact study.pdf` from the same environment.

### CT and X-ray dataset check

A CT study reconstructs cross-sectional slices from multiple X-ray measurements. A radiograph is a projection with overlapping anatomy. CT exports can include slice or orientation labels, while a chest radiograph may carry laterality, view and positioning markers. The redactor operates on the visible export of either modality. It does not reconstruct a volume or interpret disease. [CT overview](https://www.radiologyinfo.org/en/info/chestct) and [chest radiography overview](https://www.radiologyinfo.org/en/info/chestrad).

Download the following two files to a local data folder for the optional integration test:

- **CT:** [OrganAMNIST archive](https://zenodo.org/records/10519652/files/organamnist.npz?download=1), part of MedMNIST by Yang et al. (CC BY 4.0). The first test image is a 28-by-28 axial abdominal CT crop. Its small size makes it convenient for testing the document pipeline. For studies with original CT resolution and multiple slices, select a CT series from [TCIA LIDC-IDRI](https://www.cancerimagingarchive.net/collection/lidc-idri/) and export selected slices as display PNGs using a recorded window and level.
- **X-ray:** [MCUCXR_0001_0.png](https://data.lhncbc.nlm.nih.gov/public/Tuberculosis-Chest-X-ray-Datasets/Montgomery-County-CXR-Set/MontgomerySet/CXR_png/MCUCXR_0001_0.png), provided by the Montgomery County Department of Health and Human Services and the US National Library of Medicine. Individual images can be downloaded from the [NLM collection](https://data.lhncbc.nlm.nih.gov/public/Tuberculosis-Chest-X-ray-Datasets/Montgomery-County-CXR-Set/MontgomerySet/CXR_png/index.html). See [Jaeger et al., Two public chest X-ray datasets](https://qims.amegroups.org/article/view/5132/html).

With the project environment active, run:

```shell
python check_public_samples.py data/organamnist.npz data/MCUCXR_0001_0.png
```

The check creates a two-page PDF in memory. It adds a fictional name and an approved view label to each page, runs both modes, and checks the rendered regions. The targets are added for testing because dataset disease labels do not identify the locations of PHI. This check does not measure clinical de-identification accuracy.

## Public PIB report benchmark

From this project folder, install the optional benchmark dependencies and run the pilot:

```powershell
uv pip install --python .\.venv\Scripts\python.exe -r requirements-benchmark.txt
.\.venv\Scripts\python.exe benchmark_pib.py
```

The runner downloads two synthetic report pages from [Paint It, Black](https://huggingface.co/datasets/disi-unibo-nlp/paint-it-black), one MRI and one CT, in clean and hard versions. Downloads are cached under `output/pib-pilot`. Each folder contains the reference annotations, a PNG, an image-only PDF made from that PNG, both redacted outputs, and a CSV with one row per identifier.

- **OCR exact** counts reference text boxes read exactly by RapidOCR after whitespace normalization. Supplying the correct region isolates recognition from text detection.
- **Phileas exact and Presidio exact** count identifiers covered by one exact span, ignoring category, when each engine receives the reference string alone. Phileas uses the project's configured rules. Presidio uses its English recognizers, the small English spaCy model, and a 0.5 threshold. These positive-only, context-free tests cannot estimate precision or full-page entity recall.
- **PNG/PDF box black** requires every pixel in every reference rectangle for an entity to be black in the final output. This strict test includes blank space inside a box. A failed box needs visual review to determine whether text remains readable. Inspect the surrounding content too, since excessive redaction can pass this test. Both formats use the CLI's conservative redaction method.

Compare clean and hard results within the same source page. Raw CT, MRI and X-ray scans require a separate image benchmark.

