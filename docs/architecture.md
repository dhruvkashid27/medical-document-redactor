# How the PNG redactor works

The [CLI](../medical_redaction/cli.py) handles paths, command selection and file creation. The [core module](../medical_redaction/redactor.py) takes PNG bytes and returns PNG bytes. The [REST adapter](../medical_redaction/api.py) uses the same PNG and PDF classes without writing a temporary scan to disk.

### From pixels to a decision

1. **Decode and validate.** Pillow verifies the PNG and checks its frame count and orientation. OpenCV decodes the pixels at their original depth. Alpha is composited onto black. Inputs with unsupported transparency or a non-default orientation require preprocessing.
2. **Find text.** RapidOCR detects text regions on an 8-bit preview. For 16-bit input, normalization affects the preview only. Each detected quadrilateral becomes a padded, axis-aligned rectangle clipped to the image boundary. With no detections and no manual boxes, processing stops for review.
3. **Classify the region.** For the named CLI commands, OCR reads each crop. A region is preserved only when confidence is at least 0.90 and the entire normalized text matches an entry in `VIEW_LABELS`, such as `CHEST PA`. Normalization uppercases text and collapses whitespace. Every other detection is marked sensitive. A manual box is always sensitive. This conservative rule can cover harmless text.
4. **Render.** Both commands use the same decisions. Redaction writes zero into the sensitive rectangles. Scan draws hollow, two-pixel outlines, with sensitive outlines drawn last where edges overlap. Coordinates use a top-left origin with exclusive right and bottom bounds.
5. **Encode.** OpenCV creates a fresh PNG from the rendered pixels without copying the input metadata. The CLI saves to a new file and rejects an existing destination.

### Python interface

Create an instance per processing worker to reuse the OCR engine. The two named commands map to `scan` and `redact_phi`:

```python
from medical_redaction.redactor import PngRedactor

worker = PngRedactor()
preview_png = worker.scan(input_png_bytes)
output_png = worker.redact_phi(input_png_bytes)
```

Both methods accept `regions=((left, top, right, bottom), ...)`. The older `redact(data)` method masks all detected text. Its optional `selective=True` mode uses Phileas filters for recognized identifiers and may preserve unmatched names or IDs. The named CLI commands use the view-label rule above.

### Evidence and limits

The [tests](../tests/test_redactor.py) exercise a synthetic page through the CLI, inspect the output pixels and metadata, check overwrite protection, cover a recognized email via Phileas, and check 16-bit handling with a manual region. They also cover invalid input, no detections, and agreement between debug outlines and redaction. Text outside detected or manually supplied regions can survive. Real-scan detection accuracy and clinical suitability have not been measured.

### PDF adapter

The CLI routes named commands by input suffix. `PdfRedactor.process(pdf_bytes, mode="redact")` uses the PNG engine supplied to its constructor. PyMuPDF renders the visible crop and rotation of each page, including visible annotation appearances, on a white background at 144 DPI. The adapter processes each raster in memory and embeds only its resulting pixels into a new page with the original displayed width and height. It never copies PDF page objects, file attachments, searchable text, form fields or source metadata. The result is a display copy with finite resolution. Debug PDFs still expose the content of visible labels.

Encrypted PDFs are rejected. An OCR or box-validation failure identifies the affected page and the CLI writes no partial result. Tests exercise both commands, mixed page sizes, retained image regions, readable debug labels, handling of pages without text and removal of document objects.

## Verification mode

The PDF adapter asks the PNG scanner to record the coordinates and decision behind each outline. It adds numbered markers and a separate key to an expanded page. Only this review mode adds text to the page. Applied Phileas filter types explain matches within high-confidence masked OCR regions. They do not determine the conservative mask. Presidio is used only in the optional benchmark.

The WSGI adapter handles HTTP routing and response headers. It reuses one engine per single-threaded worker. The CLI handles local paths and manual rectangles. Neither adapter requires the benchmark dependencies.
