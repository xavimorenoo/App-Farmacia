from contextlib import contextmanager
from threading import Lock
from typing import NamedTuple

import pypdfium2 as pdfium

_pdfium_lock = Lock()


class ProtectedPdfError(ValueError):
    pass


@contextmanager
def open_pdf(content: bytes):
    # PDFium requires serialization even when threads work on different documents.
    with _pdfium_lock:
        try:
            document = pdfium.PdfDocument(content)
        except pdfium.PdfiumError as exc:
            if exc.err_code == pdfium.raw.FPDF_ERR_PASSWORD:
                raise ProtectedPdfError from exc
            raise
        with document:
            if pdfium.raw.FPDF_GetSecurityHandlerRevision(document) >= 0:
                raise ProtectedPdfError
            yield document


class _TextRect(NamedTuple):
    left: float
    bottom: float
    right: float
    top: float

    @property
    def height(self) -> float:
        return self.top - self.bottom

    def enclosing(self, other: "_TextRect") -> "_TextRect":
        return _TextRect(
            min(self.left, other.left),
            min(self.bottom, other.bottom),
            max(self.right, other.right),
            max(self.top, other.top),
        )


def text_paragraphs(text_page):
    # PDFium may split one line into several rectangles when the font changes.
    lines: list[_TextRect] = []
    for index in range(text_page.count_rects()):
        rect = _TextRect(*text_page.get_rect(index))
        if rect.height <= 0 or rect.right <= rect.left:
            continue
        if lines and _same_line(lines[-1], rect):
            lines[-1] = lines[-1].enclosing(rect)
        else:
            lines.append(rect)

    # Keep wrapped sentences together, but split at vertical gaps and column changes.
    paragraphs: list[_TextRect] = []
    for index, line in enumerate(lines):
        if index and _next_wrapped_line(lines[index - 1], line):
            paragraphs[-1] = paragraphs[-1].enclosing(line)
        else:
            paragraphs.append(line)

    for rect in sorted(paragraphs, key=lambda rect: (-rect.top, rect.left)):
        text = text_page.get_text_bounded(*rect).replace("\r\n", "\n").strip()
        if text:
            yield text


def _same_line(previous: _TextRect, current: _TextRect) -> bool:
    overlap = min(previous.top, current.top) - max(previous.bottom, current.bottom)
    horizontal_gap = max(previous.left, current.left) - min(previous.right, current.right)
    return overlap >= min(previous.height, current.height) / 2 and horizontal_gap <= max(
        previous.height, current.height
    )


def _next_wrapped_line(previous: _TextRect, current: _TextRect) -> bool:
    height = max(previous.height, current.height)
    return (
        current.bottom < previous.bottom
        and -height / 4 <= previous.bottom - current.top <= height
        and abs(previous.left - current.left) <= 2 * height
        and height <= 1.5 * min(previous.height, current.height)
    )
