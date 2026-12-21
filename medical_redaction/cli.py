"""Command-line entry point for medical PNG and PDF redaction."""

import argparse
from pathlib import Path
import sys

from medical_redaction.redactor import PngRedactor


def main():
    parser = argparse.ArgumentParser(description="Redact or inspect a PNG or multi-page PDF.")
    legacy = len(sys.argv) > 1 and sys.argv[1] not in ("redact", "scan", "verify", "-h", "--help")
    if legacy:
        parser.add_argument("input", type=Path)
        parser.add_argument("output", type=Path)
        parser.add_argument("--selective", action="store_true")
    else:
        parser.add_argument("command", choices=("redact", "scan", "verify"),
                            help="Black out likely PHI or draw debug outlines.")
        parser.add_argument("input", type=Path)
        parser.add_argument("-o", "--output", type=Path, help="New output path in the input format.")
        parser.add_argument("--page-box", nargs=5, type=int, action="append", default=[],
                            metavar=("PAGE", "LEFT", "TOP", "RIGHT", "BOTTOM"),
                            help="PDF only: mask a box on one 1-based page, in 144-DPI pixels.")
    parser.add_argument("--box", type=int, nargs=4, action="append", default=[],
                        metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
                        help="Always cover this rectangle. Repeat for additional regions.")
    args = parser.parse_args()
    extension = ".png" if legacy else args.input.suffix.lower()
    if extension not in (".png", ".pdf"):
        parser.error("Supply a PNG or PDF input.")
    if not legacy and args.command == "verify" and extension != ".pdf":
        parser.error("verify requires a PDF")
    page_regions = {}
    for page, *box in getattr(args, "page_box", []):
        if extension != ".pdf":
            parser.error("--page-box requires PDF input.")
        page_regions.setdefault(page, []).append(tuple(box))
    if args.output is None:
        suffix = "redacted" if args.command == "redact" else args.command
        args.output = args.input.with_name(f"{args.input.stem}-{suffix}{extension}")
    if args.output.suffix.lower() != extension:
        parser.error(f"Choose an output filename ending in {extension}.")
    try:
        if args.output.exists():
            raise FileExistsError("Choose a new output path. The destination already exists.")
        engine = PngRedactor()
        data = args.input.read_bytes()
        regions = tuple(map(tuple, args.box))
        if legacy:
            output = engine.redact(data, selective=args.selective, regions=regions)
        elif extension == ".pdf":
            from medical_redaction.pdf_redactor import PdfRedactor

            output = PdfRedactor(engine).process(data, mode=args.command, regions=regions,
                                                  page_regions=page_regions)
        elif args.command == "scan":
            output = engine.scan(data, regions=regions)
        else:
            output = engine.redact_phi(data, regions=regions)
        with args.output.open("xb") as handle:
            try:
                handle.write(output)
            except OSError:
                handle.close()
                args.output.unlink()
                raise
    except (OSError, ValueError, SyntaxError) as error:
        parser.exit(1, f"Redaction failed: {error}\n")
    print(f"Saved {args.output}")
    if not legacy and args.command in ("scan", "verify"):
        print("Debug preview contains the original identifiers.")
    else:
        print("Review the output for missed identifiers before sharing.")


if __name__ == "__main__":
    main()
