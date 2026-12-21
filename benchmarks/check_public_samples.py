"""Run an optional two-page PDF check with downloaded CT and radiograph data."""

import argparse
import hashlib
from io import BytesIO
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image

from medical_redaction.pdf_redactor import PdfRedactor
from medical_redaction.redactor import PngRedactor


def check(ct_archive: Path, radiograph: Path) -> None:
    """Check one OrganAMNIST crop and one Montgomery radiograph with a known overlay."""
    if hashlib.md5(ct_archive.read_bytes()).hexdigest() != "68e3f8846a6bd62f0c9bf841c0d9eacc":
        raise ValueError("Expected the original 28-pixel organamnist.npz archive.")
    with np.load(ct_archive, allow_pickle=False) as ct:
        crop = Image.fromarray(ct["test_images"][0])
    with Image.open(radiograph) as source:
        values = np.asarray(source).astype(np.float32)
        low, high = np.percentile(values, (0.1, 99.9))
        xray = Image.fromarray((255 * np.clip((values - low) / (high - low), 0, 1)).astype("uint8"))
        xray.thumbnail((800, 800))
    with pymupdf.open() as document:
        for view, image in [("AXIAL", crop), ("CHEST PA", xray)]:
            stream = BytesIO()
            image.save(stream, format="PNG")
            page = document.new_page(width=400, height=490)
            page.insert_text((18, 28), "PATIENT: DEMO PERSON", fontsize=16)
            page.insert_text((18, 62), view, fontsize=16)
            page.insert_image((18, 82, 382, 468), stream=stream.getvalue())
        original = document.tobytes()
    engine = PdfRedactor(PngRedactor())
    for mode in ("redact", "scan"):
        with pymupdf.open(stream=engine.process(original, mode=mode)) as out:
            assert len(out) == 2
            for page in out:
                raster = page.get_pixmap(dpi=144)
                rgb = np.frombuffer(raster.samples, np.uint8).reshape(raster.height, raster.width, 3)
                assert not page.get_text().strip()
                if mode == "redact":
                    assert (rgb[35:55, 38:350] == 0).all()
                else:
                    assert np.any(np.all(rgb[:80] == [255, 0, 0], axis=2))
                    assert np.any(np.all(rgb[80:145] == [0, 255, 0], axis=2))
        print(f"{mode}: public CT and X-ray checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ct_archive", type=Path)
    parser.add_argument("radiograph", type=Path)
    args = parser.parse_args()
    check(args.ct_archive, args.radiograph)
