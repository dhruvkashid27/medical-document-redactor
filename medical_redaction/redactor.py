"""Local redaction of visible text in a single PNG image."""

from io import BytesIO
from math import ceil, floor

import cv2
import numpy as np
from PIL import Image
from phileas.policy.policy import Policy
from phileas.services.filter_service import FilterService
from rapidocr_onnxruntime import RapidOCR


# Only standalone, recognized acquisition/view labels are safe to preserve.
VIEW_LABELS = {
    "L", "R", "LEFT", "RIGHT", "AP", "PA", "LATERAL", "AXIAL", "CORONAL",
    "SAGITTAL", "CHEST", "CHEST PA", "CHEST AP", "SUPINE", "ERECT",
    "PORTABLE", "INSPIRATION", "EXPIRATION",
}


class PngRedactor:
    """Construct once per worker and call redact with the original PNG bytes."""

    def __init__(self):
        self.ocr = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
        self.policy = Policy.from_dict({
            "identifiers": {
                name: {name + "FilterStrategies": [{"strategy": "REDACT"}]}
                for name in (
                    "emailAddress", "ssn", "date", "phoneNumber", "streetAddress",
                    "passportNumber", "driversLicense", "creditCard", "age",
                )
            }
        })

    def redact(self, data: bytes, *, selective: bool = False,
               regions: tuple[tuple[int, int, int, int], ...] = ()) -> bytes:
        """Return a new PNG. Extra regions use left, top, right, bottom (exclusive)."""
        return self._process(data, regions, "selective" if selective else "all")

    def redact_phi(self, data: bytes, *, regions=()) -> bytes:
        """Black out likely PHI and uncertain text; keep known view labels."""
        return self._process(data, regions, "redact")

    def scan(self, data: bytes, *, regions=(), audit=None) -> bytes:
        """Return a debug PNG with visible text and hollow red/green outlines."""
        return self._process(data, regions, "scan", audit)

    def _process(self, data, regions, mode, audit=None):
        with Image.open(BytesIO(data), formats=["PNG"]) as source:
            source.verify()
        with Image.open(BytesIO(data), formats=["PNG"]) as source:
            if source.n_frames != 1 or getattr(source, "is_animated", False):
                raise ValueError("Only single-frame PNG files are supported.")
            if source.getexif().get(274, 1) != 1:
                raise ValueError("Normalize the image orientation before redaction.")
            transparent = "transparency" in source.info

        pixels = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
        if pixels is None:
            raise ValueError("Invalid PNG pixel data.")
        if transparent and (pixels.ndim != 3 or pixels.shape[2] != 4):
            raise ValueError("Flatten PNG transparency before redaction.")
        if pixels.ndim == 3 and pixels.shape[2] == 4:
            # Flatten transparency so hidden RGB samples cannot survive in the PNG.
            alpha = pixels[:, :, 3:].astype(np.float64) / np.iinfo(pixels.dtype).max
            pixels = np.rint(pixels[:, :, :3] * alpha).astype(pixels.dtype)

        height, width = pixels.shape[:2]
        for left, top, right, bottom in regions:
            if not (0 <= left < right <= width and 0 <= top < bottom <= height):
                raise ValueError("A manual region is empty or outside the image.")

        preview = pixels
        if pixels.dtype == np.uint16:
            preview = cv2.normalize(pixels, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
        if preview.ndim == 2:
            preview = cv2.cvtColor(preview, cv2.COLOR_GRAY2BGR)

        boxes, _ = self.ocr(preview, use_cls=False, use_rec=False)
        if not boxes and not regions:
            raise ValueError("No text detected. Review the image and supply --box if needed.")

        service = FilterService() if mode == "selective" or audit is not None else None
        decisions = []
        for box in boxes or []:
            xs, ys = zip(*box)
            left = max(0, floor(min(xs)) - 4)
            top = max(0, floor(min(ys)) - 4)
            right = min(width, ceil(max(xs)) + 5)
            bottom = min(height, ceil(max(ys)) + 5)
            reason = "Uncertain OCR"
            sensitive = True
            if mode != "all":
                crop = preview[top:bottom, left:right]
                recognized, _ = self.ocr(crop, use_det=False, use_cls=True, use_rec=True)
                if recognized:
                    text, confidence = recognized[0][:2]
                    if text.strip() and confidence >= 0.9:
                        if mode != "selective":
                            sensitive = " ".join(text.upper().split()) not in VIEW_LABELS
                            reason = "Default mask" if sensitive else "View label"
                            if audit is not None and sensitive:
                                spans = service.filter(self.policy, "image", "page", text).spans
                                rules = sorted({str(s.filter_type) for s in spans if s.applied})
                                if rules:
                                    reason = "Phileas: " + ", ".join(rules)
                        else:
                            result = service.filter(self.policy, "image", "page", text)
                            sensitive = bool(result.spans)
            if audit is not None:
                audit.append((left, top, sensitive, reason))
            decisions.append(((left, top, right, bottom), sensitive))

        if audit is not None:
            audit.extend((x, y, True, "Manual box") for x, y, _, _ in regions)
        decisions.extend((region, True) for region in regions)
        if mode == "scan":
            if pixels.ndim == 2:
                pixels = cv2.cvtColor(pixels, cv2.COLOR_GRAY2BGR)
            peak = int(np.iinfo(pixels.dtype).max)
            # Draw sensitive regions last where outlines overlap.
            for (left, top, right, bottom), sensitive in sorted(decisions, key=lambda item: item[1]):
                color = (0, 0, peak) if sensitive else (0, peak, 0)
                cv2.rectangle(pixels, (left, top), (right - 1, bottom - 1), color, 2)
        else:
            for (left, top, right, bottom), sensitive in decisions:
                if sensitive:
                    pixels[top:bottom, left:right] = 0
        ok, encoded = cv2.imencode(".png", pixels)
        if not ok:
            raise ValueError("Could not encode output PNG.")
        return encoded.tobytes()
