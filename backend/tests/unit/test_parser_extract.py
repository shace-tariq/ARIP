"""Unit tests for text extraction (§9 step 1-2).

Fixture documents are generated in-memory (no binary files committed to
git) using the same libraries the extractor relies on.
"""

from __future__ import annotations

import io

import fitz
import pytest
from docx import Document
from PIL import Image, ImageDraw

from app.ml.parser.base import UnsupportedDocumentTypeError
from app.ml.parser.extract import extract_text


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _make_scanned_pdf_bytes(text: str) -> bytes:
    """A PDF with no text layer — only a rendered image of the text."""
    image = Image.new("RGB", (600, 200), color="white")
    draw = ImageDraw.Draw(image)
    draw.text((10, 80), text, fill="black")
    buf = io.BytesIO()
    image.save(buf, format="PNG")

    doc = fitz.open()
    page = doc.new_page(width=600, height=200)
    page.insert_image(page.rect, stream=buf.getvalue())
    data = doc.tobytes()
    doc.close()
    return data


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_image_bytes(text: str) -> bytes:
    image = Image.new("RGB", (600, 200), color="white")
    draw = ImageDraw.Draw(image)
    draw.text((10, 80), text, fill="black")
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def test_extract_pdf_text_layer() -> None:
    data = _make_pdf_bytes("Jane Doe Resume - Senior Software Engineer")
    result = extract_text(data, "resume.pdf")
    assert "Jane Doe" in result.text
    assert result.used_ocr is False


def test_extract_pdf_falls_back_to_ocr_when_no_text_layer() -> None:
    data = _make_scanned_pdf_bytes("SCANNEDTEXT")
    result = extract_text(data, "scan.pdf")
    assert result.used_ocr is True
    assert "SCANNEDTEXT" in result.text.upper().replace(" ", "")


def test_extract_docx() -> None:
    data = _make_docx_bytes(["John Smith", "Senior Engineer"])
    result = extract_text(data, "resume.docx")
    assert "John Smith" in result.text
    assert "Senior Engineer" in result.text
    assert result.used_ocr is False


def test_extract_txt() -> None:
    data = b"Plain text resume\nSkills: Python"
    result = extract_text(data, "resume.txt")
    assert "Plain text resume" in result.text
    assert result.used_ocr is False


def test_extract_image_uses_ocr() -> None:
    data = _make_image_bytes("IMAGETEXT")
    result = extract_text(data, "resume.png")
    assert result.used_ocr is True
    assert "IMAGETEXT" in result.text.upper().replace(" ", "")


def test_extract_unsupported_extension_raises() -> None:
    with pytest.raises(UnsupportedDocumentTypeError):
        extract_text(b"whatever", "resume.exe")
