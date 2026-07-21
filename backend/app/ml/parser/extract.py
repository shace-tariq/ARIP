"""Local text extraction.

The deployed API keeps this module lightweight:
- TXT uses plain decoding.
- DOCX uses the standard ZIP/XML structure instead of python-docx.
- Text-native PDFs use pypdf.
- OCR and scanned-PDF rendering are optional local capabilities provided by
  the `documents` extra plus the system `tesseract-ocr` binary.
"""

from __future__ import annotations

import io
import zipfile
from xml.etree import ElementTree

from app.core.config import get_settings
from app.ml.parser.base import (
    DocumentExtractionDependencyError,
    ExtractedText,
    UnsupportedDocumentTypeError,
)

_PDF_EXTENSIONS = {".pdf"}
_DOCX_EXTENSIONS = {".docx"}
_TXT_EXTENSIONS = {".txt"}
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
_WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _extension(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


def extract_text(data: bytes, filename: str) -> ExtractedText:
    """Extract text from raw file bytes, dispatching on extension."""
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
    from pypdf import PdfReader

    min_chars = get_settings().ocr_min_chars_per_page
    reader = PdfReader(io.BytesIO(data))
    pages: list[str] = []
    saw_sparse_page = False

    for page in reader.pages:
        page_text = (page.extract_text() or "").strip()
        if len(page_text) < min_chars:
            saw_sparse_page = True
        pages.append(page_text)

    text = "\n\n".join(pages).strip()
    if saw_sparse_page:
        try:
            return _extract_pdf_with_local_ocr(data)
        except DocumentExtractionDependencyError:
            if text:
                return ExtractedText(text=text, used_ocr=False)
            raise

    return ExtractedText(text=text, used_ocr=False)


def _extract_pdf_with_local_ocr(data: bytes) -> ExtractedText:
    try:
        import fitz
        import pytesseract
        from PIL import Image
        from pytesseract.pytesseract import TesseractNotFoundError
    except ImportError as exc:
        raise DocumentExtractionDependencyError(
            "This PDF has no extractable text layer and needs OCR. Install "
            "`tip-backend[documents]` in a worker/local environment, or set "
            "DOCUMENT_PARSER_PROVIDER=remote_http with a parser service."
        ) from exc

    min_chars = get_settings().ocr_min_chars_per_page
    used_ocr = False
    pages: list[str] = []

    try:
        with fitz.open(stream=data, filetype="pdf") as doc:
            for page in doc:
                page_text = page.get_text().strip()
                if len(page_text) < min_chars:
                    pix = page.get_pixmap(dpi=200)
                    image = Image.open(io.BytesIO(pix.tobytes("png")))
                    page_text = pytesseract.image_to_string(image).strip()
                    used_ocr = True
                pages.append(page_text)
    except TesseractNotFoundError as exc:
        raise DocumentExtractionDependencyError(
            "OCR requires the system `tesseract-ocr` binary. Use a containerized "
            "worker/parser service for scanned PDFs and image resumes in production."
        ) from exc

    return ExtractedText(text="\n\n".join(pages).strip(), used_ocr=used_ocr)


def _extract_docx(data: bytes) -> ExtractedText:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            document_xml = archive.read("word/document.xml")
    except (KeyError, zipfile.BadZipFile) as exc:
        raise UnsupportedDocumentTypeError("Invalid DOCX document.") from exc

    root = ElementTree.fromstring(document_xml)
    paragraphs: list[str] = []
    for paragraph in root.iter(f"{_WORD_NS}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{_WORD_NS}t")).strip()
        if text:
            paragraphs.append(text)
    return ExtractedText(text="\n".join(paragraphs).strip(), used_ocr=False)


def _extract_txt(data: bytes) -> ExtractedText:
    return ExtractedText(text=data.decode("utf-8", errors="ignore").strip(), used_ocr=False)


def _extract_image(data: bytes) -> ExtractedText:
    try:
        import pytesseract
        from PIL import Image
        from pytesseract.pytesseract import TesseractNotFoundError
    except ImportError as exc:
        raise DocumentExtractionDependencyError(
            "Image resume OCR requires `tip-backend[documents]` and the system "
            "`tesseract-ocr` binary, or a remote parser service."
        ) from exc

    try:
        image = Image.open(io.BytesIO(data))
        text = pytesseract.image_to_string(image).strip()
    except TesseractNotFoundError as exc:
        raise DocumentExtractionDependencyError(
            "OCR requires the system `tesseract-ocr` binary. Use a containerized "
            "worker/parser service for image resumes in production."
        ) from exc
    return ExtractedText(text=text, used_ocr=True)
