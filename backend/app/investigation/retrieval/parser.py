"""File validation, SHA-256 hashing, and safe text extraction for .md, .txt, and .pdf."""

import hashlib
import io
from pathlib import Path

from pypdf import PdfReader

ALLOWED_EXTENSIONS = {".md", ".txt", ".pdf"}
MAX_DOCUMENT_BYTES = 5 * 1024 * 1024  # 5 MiB


class DocumentValidationError(ValueError):
    """Raised when an uploaded document fails type, size, or parsing checks."""


def validate_and_extract_text(
    filename: str, raw_bytes: bytes, max_bytes: int = MAX_DOCUMENT_BYTES
) -> tuple[str, str, str]:
    """Validate extension/size, compute SHA-256, and extract plain text safely."""
    if not raw_bytes:
        raise DocumentValidationError("Uploaded document is empty")
    if len(raw_bytes) > max_bytes:
        raise DocumentValidationError(
            f"Document size {len(raw_bytes)} bytes exceeds limit of {max_bytes} bytes"
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentValidationError(
            f"Unsupported file extension '{ext}'. Allowed: .md, .txt, .pdf"
        )

    sha256 = hashlib.sha256(raw_bytes).hexdigest()

    if ext in {".md", ".txt"}:
        text = raw_bytes.decode("utf-8", errors="replace").strip()
        content_type = "text/markdown" if ext == ".md" else "text/plain"
    else:
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() or "" for page in reader.pages]
            text = "\n\n".join(p.strip() for p in pages if p.strip()).strip()
            content_type = "application/pdf"
        except Exception as exc:
            raise DocumentValidationError(f"Failed to parse PDF document: {exc}") from exc

    if not text:
        raise DocumentValidationError("No extractable text found in document")

    return text, sha256, content_type
