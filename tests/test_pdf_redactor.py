import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pymupdf

from medical_redaction.pdf_redactor import PdfRedactor
from medical_redaction.redactor import PngRedactor


def sample():
    with pymupdf.open() as doc:
        for i, size in enumerate([(320, 180), (220, 320)]):
            page = doc.new_page(width=size[0], height=size[1])
            page.insert_text((15, 30), "MRN: 123456", fontsize=15)
            page.insert_text((15, 70), "CHEST PA", fontsize=15)
            page.draw_rect((20, 110, 80, 140), color=None, fill=(0.4 + i * 0.3,) * 3)
            page.add_text_annot((190, 100), "PRIVATE NOTE")
        doc.set_metadata({"author": "PRIVATE AUTHOR"})
        doc.embfile_add("private.txt", b"PRIVATE ATTACHMENT")
        return doc.tobytes()


class PdfTests(unittest.TestCase):
    def test_cli_and_rendered_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / "study.pdf"
            src.write_bytes(sample())
            for mode, suffix in [("redact", "redacted"), ("scan", "scan")]:
                command = [sys.executable, "-m", "medical_redaction.cli", mode, str(src)]
                subprocess.run(command, check=True, capture_output=True)
                with pymupdf.open(src.with_stem("study-" + suffix)) as out:
                    self.assertEqual(len(out), 2)
                    self.assertFalse(out.metadata["author"])
                    self.assertEqual(out.embfile_count(), 0)
                    for i, page in enumerate(out):
                        self.assertEqual(tuple(page.rect)[2:], [(320, 180), (220, 320)][i])
                        self.assertFalse(page.get_text().strip())
                        self.assertFalse(list(page.annots() or ()))
                        pix = page.get_pixmap(dpi=144)
                        a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)
                        self.assertAlmostEqual(int(a[240, 60, 0]), [102, 178][i], delta=2)
                        if mode == "redact":
                            self.assertTrue((a[42:60, 34:160] == 0).all())
                            self.assertTrue((a[110:145, 28:160] == 255).any())
                            self.assertTrue((a[110:145, 28:160] == 0).any())
                        else:
                            self.assertTrue(np.any(np.all(a[15:80] == [255, 0, 0], axis=2)))
                            self.assertTrue(np.any(np.all(a[95:160] == [0, 255, 0], axis=2)))

    def test_empty_page_requires_review_and_can_use_manual_box(self):
        engine = PdfRedactor(PngRedactor())
        with pymupdf.open() as doc:
            doc.new_page(width=150, height=150)
            raw = doc.tobytes()
        with self.assertRaisesRegex(ValueError, "PDF page 1: No text"):
            engine.process(raw)
        with self.assertRaisesRegex(ValueError, "outside this PDF"):
            engine.process(raw, page_regions={2: [(2, 2, 20, 20)]})
        with pymupdf.open(stream=engine.process(raw, page_regions={1: [(2, 2, 20, 20)]})) as result:
            self.assertEqual(result[0].get_pixmap(dpi=144).pixel(10, 10), (0, 0, 0))

    def test_rotation_crop_and_unreadable_input(self):
        engine = PdfRedactor(PngRedactor())
        with pymupdf.open() as doc:
            page = doc.new_page(width=240, height=150)
            page.set_cropbox(pymupdf.Rect(10, 10, 210, 130))
            page.set_rotation(90)
            raw = doc.tobytes()
            encrypted = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256,
                                    user_pw="test-reader", owner_pw="test-owner")
        with pymupdf.open(stream=engine.process(raw, regions=[(4, 5, 16, 17)])) as out:
            self.assertEqual(tuple(out[0].rect), (0, 0, 120, 200))
            self.assertEqual(out[0].get_pixmap(dpi=144).pixel(10, 10), (0, 0, 0))
        for invalid in [b"", b"invalid PDF", encrypted]:
            with self.subTest(length=len(invalid)), self.assertRaises(ValueError):
                engine.process(invalid)
