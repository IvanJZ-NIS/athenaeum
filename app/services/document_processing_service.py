import json
import os
from pathlib import Path
import subprocess
import sys

from flask import current_app

DOCUMENT_TYPES = {
    ".pdf": "application/pdf",
    ".md": "text/markdown",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}

def _process(path, mode):
    try:
        if not path.is_file():
            raise ValueError("The stored document is unavailable.")
        if path.stat().st_size > current_app.config["MAX_FILE_SIZE"]:
            raise ValueError("The stored document exceeds the processing size limit.")
    except OSError:
        raise ValueError("The stored document is unavailable.") from None
    worker = Path(__file__).with_name("pdf_worker.py")
    # Give the parser only the platform settings it needs. Database credentials
    # and other app configuration stay in the web process.
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "TEMP", "TMP", "TMPDIR") if key in os.environ}
    try:
        result = subprocess.run([sys.executable, "-I", str(worker), mode, str(path)],
                                capture_output=True, timeout=12, check=True, env=env,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        result = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise ValueError("Document processing took too long.") from None
    except (subprocess.CalledProcessError, OSError, ValueError):
        raise ValueError("The document could not be read.") from None
    if "error" in result:
        raise ValueError(result["error"])
    return result


def inspect_document(path):
    _process(path, "inspect")


def extract_pages(path):
    """Return bounded text with stable page, slide or section references."""
    return _process(path, "extract")["pages"]
