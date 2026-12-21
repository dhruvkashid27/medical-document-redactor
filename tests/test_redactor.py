import subprocess
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

from medical_redaction.redactor import PngRedactor


def png(image, **options):
    stream = BytesIO()
    image.save(stream, format="PNG", **options)
    return stream.getvalue()


class RedactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.redactor = PngRedactor()
        image = Image.new("L", (800, 400), 20)
        draw = ImageDraw.Draw(image)
        font = ImageFont.load_default(size=32)
        for y, label in [(20, "PATIENT: SAMPLE PERSON"), (85, "sample@example.com"),
                         (150, "MRN: 98765432")]:
            draw.text((24, y), label, font=font, fill=255)
        draw.ellipse((300, 230, 500, 370), fill=120)
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Patient", "SAMPLE PERSON")
        cls.original = np.asarray(image)
        cls.data = png(image, pnginfo=metadata)

    def test_cli_removes_every_label_and_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            src, dst = (Path(folder) / name for name in ("input.png", "output.png"))
            src.write_bytes(self.data)
            cmd = [sys.executable, "-m", "medical_redaction.cli", str(src), str(dst)]
            subprocess.run(cmd, check=True, capture_output=True)
            with Image.open(dst) as output:
                self.assertFalse(output.info)
                result = np.asarray(output)
                self.assertTrue((result[self.original > 120] == 0).all())
                np.testing.assert_array_equal(result[230:], self.original[230:])
            before = dst.read_bytes()
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(dst.read_bytes(), before)
            self.assertEqual(src.read_bytes(), self.data)

    def test_phileas_covers_recognized_email(self):
        result = np.asarray(Image.open(BytesIO(self.redactor.redact(self.data, selective=True))))
        self.assertTrue((result[85:125][self.original[85:125] > 120] == 0).all())

    def test_manual_box_and_16_bit_depth(self):
        image = Image.fromarray(np.full((120, 200), 12345, dtype=np.uint16))
        result = np.asarray(Image.open(BytesIO(
            self.redactor.redact(png(image), regions=((5, 6, 20, 21),))
        )))
        self.assertEqual(result.dtype, np.uint16)
        self.assertEqual(result[0, 0], 12345)
        self.assertTrue((result[6:21, 5:20] == 0).all())

    def test_no_detection_and_invalid_format(self):
        with self.assertRaisesRegex(ValueError, "No text"):
            self.redactor.redact(png(Image.new("L", (200, 120))))
        with self.assertRaises(OSError):
            self.redactor.redact(b"not an image")

    def test_scan_and_redact_agree(self):
        image = Image.open(BytesIO(self.data)).copy()
        draw = ImageDraw.Draw(image)
        draw.text((24, 310), "CHEST PA", font=ImageFont.load_default(size=32), fill=255)
        data = png(image)
        original = np.asarray(image)
        scan = np.asarray(Image.open(BytesIO(self.redactor.scan(data))))
        masked = np.asarray(Image.open(BytesIO(self.redactor.redact_phi(data))))
        for top, bottom in [(10, 65), (75, 135), (140, 205), (298, 360)]:
            is_phi = top != 298
            band = scan[top:bottom]
            color = [255, 0, 0] if is_phi else [0, 255, 0]
            self.assertTrue(np.any(np.all(band == color, axis=2)))
            letters = original[top:bottom] == 255
            self.assertTrue((band[letters] == 255).all())
            self.assertTrue((masked[top:bottom][letters] == (0 if is_phi else 255)).all())


if __name__ == "__main__":
    unittest.main()
