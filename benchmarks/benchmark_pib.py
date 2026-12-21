"""Run a paired public PIB pilot and save inspectable inputs, outputs, and scores."""

import csv
import json
import math
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pymupdf
from PIL import Image
from phileas.services.filter_service import FilterService
from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import NlpEngineProvider

from medical_redaction.pdf_redactor import PdfRedactor
from medical_redaction.redactor import PngRedactor

OUTPUT = Path(__file__).resolve().parents[1] / "output" / "pib-pilot"
ROWS = "https://datasets-server.huggingface.co/rows?dataset=disi-unibo-nlp%2Fpaint-it-black&config=default"
SAMPLES = {0: "sample_0003_mri_us_male.pdf", 104: "sample_0001_ct_canada_male.pdf"}


def load_page(folder, split, index, expected):
    image_file = folder / "input.png"
    metadata = folder / "reference.json"
    if not (metadata.exists() and image_file.exists()):
        url = f"{ROWS}&split={split}&offset={index}&length=1"
        with urlopen(url, timeout=60) as response:
            row = json.load(response)["rows"][0]["row"]
        if row["source_pdf"] != expected:
            raise ValueError("Dataset order changed. Verify the reference document.")
        with urlopen(row.pop("image")["src"], timeout=60) as response:
            with Image.open(BytesIO(response.read())) as image:
                image.convert("RGB").save(image_file)
        metadata.write_text(json.dumps(row, indent=2), encoding="utf-8")
    return json.loads(metadata.read_text(encoding="utf-8")), image_file.read_bytes()


def bounds(box, width, height):
    top, left, bottom, right = box
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError("Invalid reference box")
    return (math.floor(left * width), math.floor(top * height),
            math.ceil(right * width), math.ceil(bottom * height))


def score_page(folder, row, png, engine, analyzer, service):
    image = np.asarray(Image.open(BytesIO(png)).convert("RGB"))
    height, width = image.shape[:2]
    png_out = engine.redact_phi(png)
    (folder / "redacted.png").write_bytes(png_out)
    png_pixels = np.asarray(Image.open(BytesIO(png_out)))
    with pymupdf.open() as doc:
        page = doc.new_page(width=width / 2, height=height / 2)
        page.insert_image(page.rect, stream=png)
        source = doc.tobytes()
    (folder / "input.pdf").write_bytes(source)
    output = PdfRedactor(engine).process(source)
    (folder / "redacted.pdf").write_bytes(output)
    with pymupdf.open(stream=output) as doc:
        raster = doc[0].get_pixmap(dpi=144, alpha=False)
        pdf_pixels = np.asarray(raster.samples_mv).reshape(height, width, 3).copy()

    scores = []
    for item in row["annotations"]:
        text = item["text"]
        recognized = []
        png_black = pdf_black = True
        for box in item["bboxes"]:
            left, top, right, bottom = bounds(box, width, height)
            region = np.s_[top:bottom, left:right]
            result, _ = engine.ocr(image[region].copy(), use_det=False, use_cls=False)
            recognized.extend(entry[0] for entry in result or [])
            png_black &= not png_pixels[region].any()
            pdf_black &= not pdf_pixels[region].any()
        observed = " ".join(recognized)
        spans = service.filter(engine.policy, "benchmark", "page", text).spans
        predictions = analyzer.analyze(text=text, language="en", score_threshold=0.5)
        scores.append(dict(label=item["label"], reference=text, ocr=observed,
                           ocr_exact=" ".join(text.split()) == " ".join(observed.split()),
                           phileas_exact=any(s.applied and s.character_start == 0
                                             and s.character_end == len(text) for s in spans),
                           presidio_exact=any(s.start == 0 and s.end == len(text)
                                              for s in predictions),
                           png_box_black=png_black, pdf_box_black=pdf_black))
    with (folder / "scores.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=scores[0])
        writer.writeheader()
        writer.writerows(scores)
    return {key: sum(s[key] for s in scores) for key in
            ("ocr_exact", "phileas_exact", "presidio_exact", "png_box_black", "pdf_box_black")} | {"entities": len(scores)}


def main():
    engine = PngRedactor()
    provider = NlpEngineProvider(nlp_configuration={
        "nlp_engine_name": "spacy", "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}]})
    analyzer = AnalyzerEngine(nlp_engine=provider.create_engine(), supported_languages=["en"])
    service = FilterService()
    summary = {}
    for index, expected in SAMPLES.items():
        baseline = None
        for split in ("base", "hard"):
            name = f"{Path(expected).stem}-{split}"
            folder = OUTPUT / name
            folder.mkdir(parents=True, exist_ok=True)
            row, png = load_page(folder, split, index, expected)
            signature = (row["source_pdf"], row["page"], row["annotations"])
            if baseline is not None and signature != baseline:
                raise ValueError("Unpaired samples: verify page and reference annotations.")
            baseline = signature
            summary[name] = score_page(folder, row, png, engine, analyzer, service)
            print(name, summary[name], flush=True)
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
