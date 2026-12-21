"""Redact rendered PDF pages and assemble a new image-only document."""

import pymupdf

from medical_redaction.redactor import PngRedactor


class PdfRedactor:
    """Reuse one PNG engine for every page in a document."""

    dpi = 144

    def __init__(self, engine: PngRedactor):
        self.engine = engine

    def process(self, data: bytes, *, mode: str = "redact",
                regions=(), page_regions=None) -> bytes:
        """Return one PDF. Manual rectangles use rendered pixels and 1-based pages."""
        if mode not in ("redact", "scan", "verify"):
            raise ValueError("Choose redact, scan or verify.")
        transform = self.engine.redact_phi if mode == "redact" else self.engine.scan
        page_regions = page_regions or {}
        try:
            document = pymupdf.open(stream=data)
        except (pymupdf.FileDataError, pymupdf.EmptyFileError) as error:
            raise ValueError("Could not read the PDF.") from error
        with document as source, pymupdf.open() as output:
            if (not source.is_pdf or source.needs_pass
                    or source.xref_get_key(-1, "Encrypt")[0] != "null"
                    or not source.page_count):
                raise ValueError("Supply a readable, unencrypted PDF with at least one page.")
            if any(number < 1 or number > source.page_count for number in page_regions):
                raise ValueError("A manual box refers to a page outside this PDF.")
            for number, page in enumerate(source, start=1):
                raster = page.get_pixmap(dpi=self.dpi, colorspace=pymupdf.csRGB,
                                         alpha=False, annots=True)
                boxes = (*regions, *page_regions.get(number, ()))
                try:
                    audit = []
                    options = {"audit": audit} if mode == "verify" else {}
                    png = transform(raster.tobytes("png"), regions=boxes, **options)
                except ValueError as error:
                    raise ValueError(f"PDF page {number}: {error}") from error
                if mode == "verify":
                    add_review(output, page.rect, png, audit)
                    continue
                target = output.new_page(width=page.rect.width, height=page.rect.height)
                target.insert_image(target.rect, stream=png, keep_proportion=False)
            return output.tobytes(deflate=True, garbage=4)


def add_review(output, rect, png, audit):
    """Keep the source at its rendered scale and place reasons in a side panel."""
    from textwrap import wrap

    rows = []
    for index, (_, _, mask, reason) in enumerate(audit, 1):
        color = (0.76, 0.08, 0.12) if mask else (0, 0.42, 0.22)
        rows.extend((line, color) for line in wrap(f"{index}   {reason}", 35))
    x = rect.width + 14
    page = output.new_page(width=x + 210, height=max(rect.height, 110 + 13 * len(rows)))
    page.insert_image(rect, stream=png, keep_proportion=False)
    page.insert_text((x, 23), "REVIEW ONLY", fontsize=13)
    page.insert_text((x, 39), "Original text remains visible", fontsize=9)
    page.insert_text((x, 57), "RED   Mask", color=(0.76, 0.08, 0.12), fontsize=9)
    page.insert_text((x + 85, 57), "GREEN   Keep", color=(0, 0.42, 0.22), fontsize=9)
    page.insert_text((x, 75), "Region / reason", fontsize=10)
    for i, (line, color) in enumerate(rows):
        page.insert_text((x, 93 + 13 * i), line, color=color, fontsize=9)
    for index, (left, top, mask, _) in enumerate(audit, 1):
        color = (0.76, 0.08, 0.12) if mask else (0, 0.42, 0.22)
        a, b = max(0, left / 2 - 16), top / 2
        page.draw_rect((a, b, a + 15, b + 9), fill=color, color=None)
        page.insert_text((a + 1, b + 7), str(index), fontsize=7, color=(1, 1, 1))
