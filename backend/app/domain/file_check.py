"""Checks on the content of an anonymised document, whatever the browser says.

The browser rewrites every file from its pixels, so none has metadata any more. These
checks refuse a file that still has some, or that is not what it claims to be. They
cannot tell whether a name is still visible in the picture: the user reviews that.
"""

# system imports
import re
from collections.abc import Iterator

# local imports
from app.domain.errors import InvalidInput
from app.domain.records import DocumentType

_SIGNATURES = {
    DocumentType.JPEG: (0, b"\xff\xd8\xff"),
    DocumentType.PNG: (0, b"\x89PNG\r\n\x1a\n"),
    DocumentType.PDF: (0, b"%PDF-"),
}
_JPEG_APPLICATION_DATA = {0xE0, 0xE2, 0xEE}
"""JFIF, colour profile and Adobe colour transform. The others hold Exif, XMP, IPTC."""
_PNG_CHUNKS = {
    *(b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"sRGB", b"gAMA", b"cHRM"),
    *(b"iCCP", b"pHYs", b"sBIT", b"cICP", b"bKGD"),
}
_PDF_FORBIDDEN = (
    *(b"/Info", b"/Metadata", b"/Author", b"/Font", b"/Annots", b"/AcroForm"),
    *(b"/EmbeddedFile", b"/JavaScript", b"/OpenAction", b"/Rendition", b"/Launch"),
    *(b"/GoToR", b"/GoToE", b"/SubmitForm", b"/ImportData", b"/RichMedia"),
    *(b"/ObjStm", b"/Encrypt"),
)
"""Text included: the pages of an anonymised PDF are pictures only. The last two could
hide any of the others: compressed objects and encryption."""
_PDF_ESCAPE = re.compile(rb"#([0-9A-Fa-f]{2})")
"""Any character of a name may be written as its code: ``/J#61vaScript``."""
PDF_OVERLAP = 3 * max(map(len, _PDF_FORBIDDEN))
"""Bytes to keep from a part to find a name cut in two, even if it is all codes."""


def check_part(
    mime_type: DocumentType, sizes: list[int], start: int, part: bytes
) -> None:
    """Check the files that begin in ``part``, which begins at byte ``start`` of the
    whole content, and everything in it for a PDF."""
    if mime_type is DocumentType.PDF:
        check_pdf_names(part)
    position = -start
    for size in sizes:
        if 0 <= position < len(part):
            _check_beginning(mime_type, part[position : position + size])
        position += size


def check_pdf_names(data: bytes) -> None:
    """Refuse the names that an anonymised PDF never has, escaped or not."""
    names = _PDF_ESCAPE.sub(lambda code: bytes([int(code[1], 16)]), data)
    if any(word in names for word in _PDF_FORBIDDEN):
        raise InvalidInput("document_not_anonymized")


def _check_beginning(mime_type: DocumentType, data: bytes) -> None:
    offset, signature = _SIGNATURES[mime_type]
    found = data[offset : offset + len(signature)]
    # A file can begin on the very last bytes of a part.
    if not signature.startswith(found):
        raise InvalidInput("unsupported_file")
    if mime_type is DocumentType.JPEG:
        _check_jpeg(data)
    elif mime_type is DocumentType.PNG:
        for name, _ in _png_chunks(data):
            if name not in _PNG_CHUNKS:
                raise InvalidInput("document_not_anonymized")


def _check_jpeg(data: bytes) -> None:
    """Walk the segments that come before the pixels."""
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            raise InvalidInput("unsupported_file")
        marker = data[position + 1]
        if marker == 0xDA:  # the pixels
            return
        application = 0xE0 <= marker <= 0xEF
        if (application and marker not in _JPEG_APPLICATION_DATA) or marker == 0xFE:
            raise InvalidInput("document_not_anonymized")
        position += 2 + int.from_bytes(data[position + 2 : position + 4])


def _png_chunks(data: bytes) -> Iterator[tuple[bytes, int]]:
    position = 8
    while position + 8 <= len(data):
        length = int.from_bytes(data[position : position + 4])
        yield data[position + 4 : position + 8], length
        position += 12 + length
