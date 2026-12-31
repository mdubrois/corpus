"""What the server refuses to store as an anonymised file."""

# third-party imports
import pytest

# local imports
from app.domain.errors import InvalidInput
from app.domain.file_check import check_part
from app.domain.records import DocumentType
from tests.support import png


def _segment(marker: int, data: bytes) -> bytes:
    return bytes([0xFF, marker]) + (len(data) + 2).to_bytes(2) + data


def _jpeg(*segments: bytes) -> bytes:
    start = b"\xff\xd8" + _segment(0xE0, b"JFIF\0")
    return start + b"".join(segments) + _segment(0xDA, b"\0") + b"\xff\xe1pixels"


@pytest.mark.parametrize(
    ("mime_type", "data"),
    [
        (DocumentType.JPEG, _jpeg()),
        (DocumentType.JPEG, _jpeg(_segment(0xE2, b"ICC_PROFILE\0"))),
        (DocumentType.PNG, png()),
        (DocumentType.PDF, b"%PDF-1.7\n1 0 obj << /Type /Catalog >>"),
    ],
)
def test_clean_files_are_accepted(mime_type: DocumentType, data: bytes) -> None:
    check_part(mime_type, [len(data)], 0, data)


@pytest.mark.parametrize(
    ("mime_type", "data"),
    [
        (DocumentType.JPEG, _jpeg(_segment(0xE1, b"Exif\0\0GPS"))),
        (DocumentType.JPEG, _jpeg(_segment(0xFE, b"a comment"))),
        (DocumentType.PNG, png((b"tEXt", b"Author\0Marie"))),
        (DocumentType.PNG, png((b"eXIf", b"GPS"))),
        (DocumentType.PDF, b"%PDF-1.7\ntrailer << /Info 3 0 R >>"),
        (DocumentType.PDF, b"%PDF-1.7\n<< /Font << /F1 2 0 R >> >>"),
        (DocumentType.PDF, b"%PDF-1.7\n<< /S /J#61vaScript >>"),
        (DocumentType.PDF, b"%PDF-1.7\n<< /#4f#70enAction 3 0 R >>"),
        (DocumentType.PDF, b"%PDF-1.7\n<< /S /Launch >>"),
        (DocumentType.PDF, b"%PDF-1.7\n<< /Type /ObjStm /N 2 >>"),
    ],
)
def test_files_with_metadata_are_refused(mime_type: DocumentType, data: bytes) -> None:
    with pytest.raises(InvalidInput, match="document_not_anonymized"):
        check_part(mime_type, [len(data)], 0, data)


@pytest.mark.parametrize(
    ("mime_type", "data"),
    [
        (DocumentType.JPEG, b"<html><script>"),
        (DocumentType.PNG, _jpeg()),
        (DocumentType.PDF, b"MZ\x90\0"),
    ],
)
def test_files_that_are_something_else_are_refused(
    mime_type: DocumentType, data: bytes
) -> None:
    with pytest.raises(InvalidInput, match="unsupported_file"):
        check_part(mime_type, [len(data)], 0, data)


def test_every_image_of_a_sequence_is_checked_wherever_it_begins() -> None:
    clean, dirty = png(), png((b"tEXt", b"Marie"))
    content = clean + clean + dirty
    sizes = [len(clean), len(clean), len(dirty)]
    cut = len(clean) + 30  # in the middle of the second image
    check_part(DocumentType.PNG, sizes, 0, content[:cut])
    with pytest.raises(InvalidInput):
        check_part(DocumentType.PNG, sizes, cut, content[cut:])
    # An image that begins on the last bytes of a part is not refused for that.
    check_part(DocumentType.PNG, sizes[:2], 0, content[: len(clean) + 3])
