"""Redact rendered PDF pages and assemble a new image-only document."""

import pymupdf

from redactor import PngRedactor


class PdfRedactor:
    """Reuse one PNG engine for every page in a document."""

    dpi = 144

    def __init__(self, engine: PngRedactor):
        self.engine = engine

    def process(self, data: bytes, *, mode: str = "redact",
                regions=(), page_regions=None) -> bytes:
        """Return one PDF. Manual rectangles use rendered pixels and 1-based pages."""
        if mode not in ("redact", "scan"):
            raise ValueError("Choose redact or scan.")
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
                    png = transform(raster.tobytes("png"), regions=boxes)
                except ValueError as error:
                    raise ValueError(f"PDF page {number}: {error}") from error
                target = output.new_page(width=page.rect.width, height=page.rect.height)
                target.insert_image(target.rect, stream=png, keep_proportion=False)
            return output.tobytes(deflate=True, garbage=4)
