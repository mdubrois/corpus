"""Which images are attached to what is sent to the model, and how."""

# system imports
import base64
import io
import json
from typing import Any

# third-party imports
import httpx
import pytest
from dotty import InferenceRequest, Message, ToolCall
from PIL import Image

# local imports
from app.adapters.outbound.agent.images import DocumentImages
from app.adapters.outbound.agent.inference import ThinkingModel
from app.adapters.outbound.constants import (
    VIEW_MAX_IMAGE_SIDE,
    VIEW_MAX_IMAGES_PER_REQUEST,
)
from app.domain.records import DocumentType
from tests.support import FakePictures, picture

TWIN = "twin-one"


def viewed(document_id: str, *numbers: int, tool: str = "view_document") -> list[Any]:
    """A call of the tool and its answer, as they are sent."""
    call_id = f"{document_id}-{numbers}"
    content = json.dumps({"id": document_id, "name": "IRM", "images": numbers})
    call = {"id": call_id, "type": "function", "function": {"name": tool}}
    return [
        {"role": "assistant", "content": None, "tool_calls": [call]},
        {"role": "tool", "content": content, "tool_call_id": call_id},
    ]


def shown(message: dict[str, Any]) -> list[bytes]:
    """The images of a message."""
    if isinstance(message["content"], str):
        return []
    urls = [p["image_url"]["url"] for p in message["content"] if "image_url" in p]
    return [base64.b64decode(url.partition("base64,")[2]) for url in urls]


def texts(message: dict[str, Any]) -> list[str]:
    return [part["text"] for part in message["content"] if part["type"] == "text"]


@pytest.fixture
def pictures() -> FakePictures:
    found = FakePictures()
    files = {n: picture(shade=n) for n in range(1, 101)}
    found.documents = {(TWIN, "scan"): (DocumentType.PNG, files)}
    return found


async def test_images_are_attached_once_read(pictures: FakePictures) -> None:
    images = DocumentImages(pictures, TWIN)
    for _ in range(2):  # two steps of the agent
        messages = viewed("scan", 3, 7, 200)
        original = messages[1]["content"]
        await images.attach(messages)
        assert shown(messages[1]) == [picture(shade=3), picture(shade=7)]
        assert texts(messages[1]) == [
            original,
            "Image 3:",
            "Image 7:",
            "Image 200: none, or it cannot be opened.",
        ]
    assert pictures.asked == [[3, 7, 200]]


async def test_only_the_answers_of_the_tool_get_images(pictures: FakePictures) -> None:
    messages = [
        *viewed("scan", 1, tool="read_document"),
        {"role": "user", "content": viewed("scan", 1)[1]["content"]},
        *viewed("scan", 2),
    ]
    messages[-1]["content"] = "not_found"
    await DocumentImages(pictures, TWIN).attach(messages)
    assert all(shown(m) == [] for m in messages if m["content"])
    assert pictures.asked == []


async def test_the_images_of_another_twin_stay_out(pictures: FakePictures) -> None:
    messages = viewed("scan", 1)
    await DocumentImages(pictures, "twin-two").attach(messages)
    assert shown(messages[1]) == []


async def test_the_last_images_come_first(pictures: FakePictures) -> None:
    messages = []
    for start in range(1, 2 * VIEW_MAX_IMAGES_PER_REQUEST, 8):
        messages += viewed("scan", *range(start, start + 8))
    await DocumentImages(pictures, TWIN).attach(messages)
    counts = [len(shown(message)) for message in messages[1::2]]
    assert sum(counts) == VIEW_MAX_IMAGES_PER_REQUEST
    assert counts == [0, 0, 0, 8, 8, 8]
    assert "no longer attached" in texts(messages[1])[1]


async def test_a_storage_that_fails_is_asked_again(pictures: FakePictures) -> None:
    images = DocumentImages(pictures, TWIN)
    pictures.fails = True
    messages = viewed("scan", 1)
    await images.attach(messages)
    assert "could not be opened" in texts(messages[1])[1]
    pictures.fails = False
    messages = viewed("scan", 1)
    await images.attach(messages)
    assert len(shown(messages[1])) == 1


async def test_large_images_are_made_smaller_and_bad_ones_left_out(
    pictures: FakePictures,
) -> None:
    files = {1: picture(4000, 2000), 2: b"\x89PNG broken", 3: picture(kind="GIF")}
    pictures.documents[TWIN, "x-ray"] = DocumentType.PNG, files
    messages = viewed("x-ray", 1, 2, 3)
    await DocumentImages(pictures, TWIN).attach(messages)
    [small] = shown(messages[1])
    image = Image.open(io.BytesIO(small))
    assert image.size == (VIEW_MAX_IMAGE_SIDE, VIEW_MAX_IMAGE_SIDE // 2)
    assert image.format == "JPEG"
    assert "Image 2: none, or it cannot be opened." in texts(messages[1])


async def test_the_pages_of_a_pdf_are_its_images(pictures: FakePictures) -> None:
    output = io.BytesIO()
    pages = [Image.new("RGB", (80, 100), color) for color in ("red", "blue")]
    pages[0].save(output, "PDF", save_all=True, append_images=pages[1:])
    pictures.documents[TWIN, "pdf"] = DocumentType.PDF, {1: output.getvalue()}
    pictures.documents[TWIN, "bad"] = DocumentType.PDF, {1: b"%PDF-1.7 nothing"}
    messages = [*viewed("pdf", 1, 2, 3), *viewed("bad", 1)]
    await DocumentImages(pictures, TWIN).attach(messages)
    first, second = (Image.open(io.BytesIO(page)) for page in shown(messages[1]))
    assert first.size == (80, 100)
    reds = [image.convert("RGB").getpixel((5, 5))[0] for image in (first, second)]  # type: ignore[index]
    assert reds[0] > 200 > 50 > reds[1]
    assert "Image 3: none, or it cannot be opened." in texts(messages[1])
    assert shown(messages[3]) == []


async def test_the_model_receives_them(pictures: FakePictures) -> None:
    sent: list[Any] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        chunk = {"choices": [{"delta": {"content": "A"}, "finish_reason": "stop"}]}
        return httpx.Response(200, text=f"data: {json.dumps(chunk)}\n\n")

    model = ThinkingModel(httpx.MockTransport(answer), DocumentImages(pictures, TWIN))
    result = json.dumps({"id": "scan", "name": "IRM", "images": [5]})
    call = ToolCall(id="c", name="view_document", arguments="{}")
    messages = (
        Message(role="assistant", tool_calls=(call,)),
        Message(role="tool", tool_call_id="c", content=result),
    )
    request = InferenceRequest(
        model="m", api_key="k", messages=messages, data_collection="deny"
    )
    await model.complete(request, lambda _: None)
    assert shown(sent[0]["messages"][1]) == [picture(shade=5)]
    assert sent[0]["provider"] == {"data_collection": "deny"}
    assert messages[1].content == result
