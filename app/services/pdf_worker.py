"""Bounded parser entry point. Output contains only numbered text or generic errors."""

import json
import logging
from pathlib import Path
import sys

from pypdf import PdfReader
from pypdf._configuration import apply_configuration


def extract(path, mode):
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            return {"error": "The stored file is not a PDF."}
        stream.seek(0)
        reader = PdfReader(stream, root_object_recovery_limit=250, xref_stream_maximum_entries=50_000)
        if reader.is_encrypted:
            if mode == "inspect":
                return {}
            return {"error": "Encrypted PDFs can be downloaded but their text cannot be read here."}
        if mode == "inspect":
            if len(reader.pages) == 0:
                return {"error": "The PDF contains no pages."}
            return {}
        if len(reader.pages) > 100:
            return {"error": "Text extraction supports PDFs of up to 100 pages."}
        pages = []
        total = 0
        for page_number, page in enumerate(reader.pages, 1):
            content = page.get_contents()
            if content and len(content.get_data()) > 2_000_000:
                return {"error": f"Page {page_number} exceeds the PDF processing limit."}
            text = (page.extract_text() or "").strip()
            total += len(text)
            if total > 150_000:
                return {"error": "The document exceeds the text processing limit."}
            if text:
                pages.append({"page": page_number, "text": text})
        if not pages:
            return {"error": "This PDF has no extractable text. Scanned pages require OCR before summarization."}
        return {"pages": pages}


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        with apply_configuration(
            maximum_declared_stream_length=10_000_000,
            array_based_stream_maximum_output_length=4_000_000,
            zlib_maximum_output_length=4_000_000,
            run_length_maximum_output_length=4_000_000,
            lzw_maximum_output_length=4_000_000,
            brotli_maximum_output_length=4_000_000,
            stream_decoding_work_maximum_length=12_000_000,
            jbig2dec_binary=None,
        ):
            path = Path(sys.argv[2])
            if path.suffix == ".pdf":
                output = extract(path, sys.argv[1])
            else:
                # Isolated Python omits the script directory from its import path.
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                from text_document import document_text
                output = document_text(path, sys.argv[1])
    except Exception:
        output = {"error": "The document is malformed or exceeds the processing limits."}
    print(json.dumps(output, ensure_ascii=True))
