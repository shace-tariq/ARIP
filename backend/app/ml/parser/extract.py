"""Text extraction (§9 step 1-2).

Dispatches by file extension: PDF (PyMuPDF, OCR fallback per page when the
text layer is sparse), DOCX (python-docx), TXT (decode), and standalone
images (direct OCR). Each function is a pure function over bytes -> text so
it is unit-testable without a running worker.
"""

from __future__ import annotations

import io

import fitz  # PyMuPDF
import pytesseract
from docx import Document
from PIL import Image

from app.core.config import get_settings
from app.ml.parser.base import ExtractedText, UnsupportedDocumentTypeError

_PDF_EXTENSIONS = {".pdf"}
_DOCX_EXTENSIONS = {".docx"}
_TXT_EXTENSIONS = {".txt"}
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}


def _extension(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


def extract_text(data: bytes, filename: str) -> ExtractedText:
    """Extract text from raw file bytes, dispatching on extension (§9 step 1)."""
    ext = _extension(filename)
    if ext in _PDF_EXTENSIONS:
        return _extract_pdf(data)
    if ext in _DOCX_EXTENSIONS:
        return _extract_docx(data)
    if ext in _TXT_EXTENSIONS:
        return _extract_txt(data)
    if ext in _IMAGE_EXTENSIONS:
        return _extract_image(data)
    raise UnsupportedDocumentTypeError(f"Unsupported file type: {ext or '(none)'}")


def _extract_pdf(data: bytes) -> ExtractedText:
    min_chars = get_settings().ocr_min_chars_per_page
    used_ocr = False
    pages: list[str] = []

    with fitz.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            page_text = page.get_text().strip()
            if len(page_text) < min_chars:
                # Sparse/empty text layer -> likely a scanned page; OCR it.
                pix = page.get_pixmap(dpi=200)
                image = Image.open(io.BytesIO(pix.tobytes("png")))
                page_text = pytesseract.image_to_string(image).strip()
                used_ocr = True
            pages.append(page_text)

    return ExtractedText(text="\n\n".join(pages).strip(), used_ocr=used_ocr)


def _extract_docx(data: bytes) -> ExtractedText:
    document = Document(io.BytesIO(data))
    paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
    return ExtractedText(text="\n".join(paragraphs).strip(), used_ocr=False)


def _extract_txt(data: bytes) -> ExtractedText:
    return ExtractedText(text=data.decode("utf-8", errors="ignore").strip(), used_ocr=False)


def _extract_image(data: bytes) -> ExtractedText:
    image = Image.open(io.BytesIO(data))
    text = pytesseract.image_to_string(image).strip()
    return ExtractedText(text=text, used_ocr=True)
