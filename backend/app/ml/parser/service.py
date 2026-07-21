"""Text-extractor provider selection.

FastAPI startup imports this module, but it does not import optional local
OCR/PDF packages. Heavy parsing runs only when a resume upload actually needs
it, or in a separate remote parser service when configured.
"""

from __future__ import annotations

import asyncio

import httpx

from app.core.config import Settings, get_settings
from app.ml.parser.base import ExtractedText, TextExtractor

_TIMEOUT_SECONDS = 60.0
_extractor: TextExtractor | None = None


class LocalTextExtractor:
    async def extract(self, data: bytes, filename: str) -> ExtractedText:
        from app.ml.parser.extract import extract_text

        return await asyncio.to_thread(extract_text, data, filename)


class RemoteHTTPTextExtractor:
    def __init__(self, url: str, api_key: str = "") -> None:
        self._url = url
        self._api_key = api_key

    async def extract(self, data: bytes, filename: str) -> ExtractedText:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        files = {"file": (filename, data, "application/octet-stream")}
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.post(self._url, headers=headers, files=files)
            response.raise_for_status()
            payload = response.json()
        return ExtractedText(
            text=str(payload.get("text", "")),
            used_ocr=bool(payload.get("used_ocr")),
        )


class UnknownDocumentParserProviderError(ValueError):
    """Raised when DOCUMENT_PARSER_PROVIDER names a provider that is not wired."""


def build_text_extractor(settings: Settings | None = None) -> TextExtractor:
    settings = settings or get_settings()
    provider = settings.document_parser_provider.lower()

    if provider == "local":
        return LocalTextExtractor()
    if provider == "remote_http":
        if not settings.document_parser_url:
            raise UnknownDocumentParserProviderError(
                "DOCUMENT_PARSER_PROVIDER=remote_http requires DOCUMENT_PARSER_URL."
            )
        return RemoteHTTPTextExtractor(
            url=settings.document_parser_url,
            api_key=settings.document_parser_api_key,
        )
    raise UnknownDocumentParserProviderError(
        "DOCUMENT_PARSER_PROVIDER must be one of: local, remote_http."
    )


def get_text_extractor() -> TextExtractor:
    global _extractor
    if _extractor is None:
        _extractor = build_text_extractor()
    return _extractor


def reset_text_extractor() -> None:
    global _extractor
    _extractor = None


async def extract_document_text(data: bytes, filename: str) -> ExtractedText:
    return await get_text_extractor().extract(data, filename)
