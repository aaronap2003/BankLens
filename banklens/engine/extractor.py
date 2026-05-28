"""
PDF text extraction using pdfplumber.

MVP scope: digital (non-scanned) PDFs only. If a PDF has no extractable text
(e.g. it's a scanned image), we raise so the UI can show a clear message.
"""
from __future__ import annotations

from typing import IO, Union

import pdfplumber


class ExtractionError(Exception):
    """Raised when a PDF cannot be turned into usable text."""


def extract_text(pdf_source: Union[str, IO[bytes]]) -> str:
    """
    Return the full text of a PDF, with pages joined by blank lines.

    Accepts either a filesystem path or a file-like object (e.g. a
    Streamlit UploadedFile).
    """
    try:
        with pdfplumber.open(pdf_source) as pdf:
            if len(pdf.pages) == 0:
                raise ExtractionError("PDF has no pages.")
            page_texts: list[str] = []
            for page in pdf.pages:
                # extract_text returns None for pages with no extractable text layer
                text = page.extract_text() or ""
                page_texts.append(text)
    except ExtractionError:
        raise
    except Exception as exc:  # pdfplumber wraps many low-level errors
        raise ExtractionError(f"Could not open PDF: {exc}") from exc

    full_text = "\n".join(page_texts).strip()

    # Guardrail: if there's effectively no text, the PDF is probably scanned
    # or password-protected. OCR is out of scope for the MVP.
    if len(full_text) < 50:
        raise ExtractionError(
            "No extractable text found. This PDF may be scanned or image-based. "
            "BankLens v1.0 only supports digital PDFs."
        )

    return full_text
