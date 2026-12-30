"""The images of documents, attached to what is sent to the model.

The tool ``view_document`` only answers which images are to be seen. They are read here,
right before the request, so that no picture is ever written in a cook graph, and that
the MCP server needs no access to the file storage.
"""

# system imports
import asyncio
import base64
import io
import json
import logging
from collections.abc import Iterable, Mapping
from typing import Any

# third-party imports
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PyPdfError

# local imports
from app.adapters.outbound.constants import (
    VIEW_JPEG_QUALITY,
    VIEW_MAX_IMAGE_BYTES,
    VIEW_MAX_IMAGE_SIDE,
    VIEW_MAX_IMAGES_PER_REQUEST,
)
from app.application.journal import VIEW_TOOL
from app.application.ports.files import DocumentPictures
from app.domain.errors import DomainError
from app.domain.records import DocumentType

logger = logging.getLogger(__name__)

_BROKEN = (OSError, ValueError, SyntaxError, Image.DecompressionBombError)
"""What Pillow raises for an image that it cannot open, or that is far too large."""
_GONE = "These images are no longer attached. View them again if you need them."
_UNREADABLE = "The images could not be opened. Do not describe them."


class DocumentImages:
    """Those of one twin, for the time of one answer: they stay in memory until then,
    because every step of the agent sends the whole conversation again."""

    def __init__(self, pictures: DocumentPictures, twin_id: str) -> None:
        self._pictures = pictures
        self._twin_id = twin_id
        self._ready: dict[tuple[str, int], str | None] = {}
        """Address of each image, with its content. None: there is no such image."""

    async def attach(self, messages: list[dict[str, Any]]) -> None:
        """Add the images to the answers of the tool, in a request for OpenRouter. The
        last ones first: there is a limit for a whole conversation."""
        calls = {
            call["id"]
            for message in messages
            for call in message.get("tool_calls") or []
            if call["function"]["name"] == VIEW_TOOL
        }
        room = VIEW_MAX_IMAGES_PER_REQUEST
        for message in reversed(messages):
            if message["role"] != "tool" or message.get("tool_call_id") not in calls:
                continue
            asked = _asked(message["content"])
            if asked is None:  # an error, or an answer that was shortened
                continue
            document_id, numbers = asked
            room -= len(numbers)
            # Older ones stay out too, even if they are fewer: the same rule for all.
            parts = (
                await self._parts(document_id, numbers) if room >= 0 else [_text(_GONE)]
            )
            message["content"] = [_text(message["content"]), *parts]

    async def _parts(
        self, document_id: str, numbers: list[int]
    ) -> list[dict[str, Any]]:
        missing = [n for n in numbers if (document_id, n) not in self._ready]
        if missing:
            try:
                kind, files = await self._pictures.pictures(
                    self._twin_id, document_id, missing
                )
            except DomainError:
                # Not kept: the storage may answer at the next step.
                logger.warning("the images of a document could not be read")
                return [_text(_UNREADABLE)]
            found = await asyncio.to_thread(_prepare, kind, files, missing)
            self._ready |= {(document_id, n): found.get(n) for n in missing}
        parts = []
        for number in numbers:
            url = self._ready[document_id, number]
            if url is None:
                parts.append(_text(f"Image {number}: none, or it cannot be opened."))
            else:
                parts.append(_text(f"Image {number}:"))
                parts.append({"type": "image_url", "image_url": {"url": url}})
        return parts


def _text(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def _asked(content: str) -> tuple[str, list[int]] | None:
    """The document and the numbers that the tool answered."""
    try:
        match json.loads(content):
            case {"id": str(document_id), "images": [*numbers]}:
                return document_id, [n for n in numbers if isinstance(n, int)]
    except ValueError:
        pass
    return None


def _prepare(
    kind: DocumentType, files: Mapping[int, bytes], numbers: Iterable[int]
) -> dict[int, str]:
    """The images that can be opened, by number. Those of a PDF are its pages."""
    if kind is DocumentType.PDF:
        files = _pages(files[1], numbers)
    found = {}
    for number, data in files.items():
        try:
            found[number] = _address(data)
        except _BROKEN:
            logger.warning("an image of a document could not be opened")
    return found


def _pages(content: bytes, numbers: Iterable[int]) -> dict[int, bytes]:
    """The picture that each page of an anonymised PDF is made of."""
    found = {}
    try:
        pages = PdfReader(io.BytesIO(content)).pages
        for number in numbers:
            if number <= len(pages) and (images := pages[number - 1].images):
                found[number] = images[0].data or b""
    except (PyPdfError, *_BROKEN, KeyError):
        logger.warning("a PDF could not be opened")
    return found


def _address(data: bytes) -> str:
    """As it is if it is small enough, like most slices of a scan. Otherwise smaller:
    the model would do it anyway, and refuses the largest ones."""
    with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as image:
        kind = image.format
        small = max(image.size) <= VIEW_MAX_IMAGE_SIDE
        if not small or len(data) > VIEW_MAX_IMAGE_BYTES:
            smaller = image.convert("RGB")
            smaller.thumbnail((VIEW_MAX_IMAGE_SIDE, VIEW_MAX_IMAGE_SIDE))
            output = io.BytesIO()
            smaller.save(output, "JPEG", quality=VIEW_JPEG_QUALITY)
            data, kind = output.getvalue(), "JPEG"
    encoded = base64.standard_b64encode(data).decode("ascii")
    return f"data:image/{str(kind).lower()};base64,{encoded}"
