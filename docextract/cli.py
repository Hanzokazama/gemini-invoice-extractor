import argparse
import sys

from dotenv import load_dotenv

from .extractor import Extractor, ExtractionError
from .validate import check_totals


def main(argv=None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Extract structured invoice data with the Gemini API."
    )
    parser.add_argument("file", help="Path to a .txt, .pdf, .png, .jpg or .webp invoice")
    args = parser.parse_args(argv)

    try:
        invoice = Extractor().extract_file(args.file)
    except ExtractionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(invoice.model_dump_json(indent=2))
    for warning in check_totals(invoice):
        print(f"warning: {warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
