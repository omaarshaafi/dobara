"""Turn an uploaded file into clean text with page numbers."""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass

import pypdfium2 as pdfium

from app.config import settings


class UnreadableDocument(ValueError):
    """The message is written for the person who uploaded the file."""


class ScannedDocument(UnreadableDocument):
    """Has pages but no text layer. Claude can read these if a key is configured."""


@dataclass
class Page:
    number: int
    text: str


IMAGE_TYPES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
}


def sniff(data: bytes) -> str:
    """Trust the bytes, not the file name or the browser's content type."""
    if data[:1024].lstrip().startswith(b"%PDF"):
        return "application/pdf"
    for magic, mime in IMAGE_TYPES.items():
        if data.startswith(magic):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if b"\x00" not in data[:4096]:
        return "text/plain"
    raise UnreadableDocument("This file type is not supported. Use a PDF, a photo or a text file.")


def read_pages(data: bytes) -> list[Page]:
    if not data.strip():
        raise UnreadableDocument("This file is empty.")
    kind = sniff(data)
    if kind.startswith("image/"):
        raise ScannedDocument("This is a photo, so there is no text to read directly.")
    if kind == "application/pdf":
        pages = _read_pdf(data)
    else:
        pages = [Page(1, _decode(data))]
    pages = [Page(p.number, normalise(p.text)) for p in pages]
    if sum(len(p.text.strip()) for p in pages) < 40:
        raise ScannedDocument("This file is a scan, so there is no text to read directly.")
    return _drop_running_headers(pages)


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _read_pdf(data: bytes) -> list[Page]:
    try:
        doc = pdfium.PdfDocument(io.BytesIO(data))
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise UnreadableDocument(
                "This PDF is password protected. Save a copy without the password and upload that."
            ) from exc
        raise UnreadableDocument("This PDF could not be opened. It may be damaged.") from exc
    try:
        if len(doc) > settings.max_pages:
            raise UnreadableDocument(
                f"This PDF has {len(doc)} pages. The limit is {settings.max_pages}."
            )
        pages = []
        for i in range(len(doc)):
            page = doc[i]
            textpage = page.get_textpage()
            pages.append(Page(i + 1, textpage.get_text_range()))
            textpage.close()
            page.close()
        return pages
    finally:
        doc.close()


def normalise(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # PDFium marks a word broken across lines with U+FFFE / U+0002.
    text = re.sub(r"[\ufffe\u0002]\n?", "", text)
    text = text.replace("\u00a0", " ").replace("\u200b", "").replace("\ufb01", "fi")
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _drop_running_headers(pages: list[Page]) -> list[Page]:
    """Remove lines repeated on most pages (letterheads, UINs, page numbers)."""
    if len(pages) < 3:
        return pages

    def shape(line: str) -> str:
        return re.sub(r"\d+", "#", line.strip().lower())

    seen: Counter[str] = Counter()
    for page in pages:
        lines = [ln for ln in page.text.split("\n") if ln.strip()]
        seen.update({shape(ln) for ln in lines[:3] + lines[-3:]})
    limit = max(3, int(len(pages) * 0.6))
    running = {s for s, n in seen.items() if n >= limit}
    return [
        Page(p.number, "\n".join(ln for ln in p.text.split("\n") if shape(ln) not in running))
        for p in pages
    ]
