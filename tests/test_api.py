import io
import unittest
from pathlib import Path

import pymupdf

from medical_redaction.api import application


def post(route, data, media="application/pdf"):
    status = []
    env = dict(PATH_INFO="/v1/" + route, REQUEST_METHOD="POST",
               CONTENT_TYPE=media, CONTENT_LENGTH=str(len(data)))
    env["wsgi.input"] = io.BytesIO(data)
    body = b"".join(application(env, lambda code, headers: status.append(code)))
    return status[0], body


class ApiTests(unittest.TestCase):
    def test_review_and_original_redaction(self):
        folder = Path(__file__).resolve().parents[1] / "data"
        data = (folder / "input.pdf").read_bytes()
        status, preview = post("verify", data)
        self.assertEqual(status, "200 OK")
        with pymupdf.open(stream=preview) as doc:
            key = doc[0].get_text()
            self.assertIn("Phileas: date", key)
            self.assertIn("Default mask", key)
        status, result = post("redact", data)
        self.assertEqual(status, "200 OK")
        with pymupdf.open(stream=result) as doc, pymupdf.open(folder / "redacted.pdf") as ref:
            self.assertEqual(doc[0].get_text(), "")
            self.assertEqual(doc[0].get_pixmap(dpi=144).samples,
                             ref[0].get_pixmap(dpi=144).samples)

    def test_errors(self):
        self.assertTrue(post("verify", b"bad", "image/png")[0].startswith("415"))
        self.assertTrue(post("redact", b"bad")[0].startswith("422"))
        self.assertTrue(post("missing", b"bad")[0].startswith("404"))
