"""How titles are grouped in requests to Claude, and its answers mapped back."""

# system imports
import json
from typing import Any

# third-party imports
import anthropic
import httpx2
import pytest

from app.adapters.outbound.agent.appointments import (
    ClaudeAppointmentCategorizer,
    SampleAppointmentCategorizer,
)
from app.domain.errors import Unavailable
from app.domain.records import AppointmentCategory

# local imports
from tests.support import made_up_access


class Api:
    """Stands for the Claude API, under the real SDK."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.requests: list[dict[str, Any]] = []
        self.stop_reason = "end_turn"
        self.status = 200
        real = anthropic.AsyncAnthropic

        def client(**options: Any) -> anthropic.AsyncAnthropic:
            transport = httpx2.MockTransport(self.answer)
            http = httpx2.AsyncClient(transport=transport)
            return real(**{**options, "max_retries": 0}, http_client=http)

        monkeypatch.setattr(anthropic, "AsyncAnthropic", client)

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        titles = json.loads(body["messages"][0]["content"])
        events = [
            {"number": int(number), "category": "dentist"}
            for number, title in titles.items()
            if "dentist" in title
        ]
        # A number that was never asked must be ignored.
        text = json.dumps({"events": [*events, {"number": 999, "category": "travel"}]})
        message = {
            "id": "msg",
            "type": "message",
            "role": "assistant",
            "model": body["model"],
            "content": [{"type": "text", "text": text}],
            "stop_reason": self.stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        return httpx2.Response(self.status, json=message)


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Api:
    return Api(monkeypatch)


CATEGORIZER = ClaudeAppointmentCategorizer(
    access=made_up_access, model="claude-haiku-5-5"
)


async def test_many_titles_share_a_request(api: Api) -> None:
    titles = [f"dentist {n}" if n % 50 == 0 else f"meeting {n}" for n in range(450)]
    answers = await CATEGORIZER.categorize(titles)
    assert len(api.requests) == 3
    assert [n for n, category in enumerate(answers) if category] == list(
        range(0, 450, 50)
    )
    assert set(answers) == {None, AppointmentCategory.DENTIST}
    request = api.requests[0]
    assert request["model"] == "claude-haiku-5-5"
    assert request["output_config"]["effort"] == "low"
    assert request["output_config"]["format"]["type"] == "json_schema"


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
async def test_an_unusable_answer_is_not_guessed(api: Api, stop_reason: str) -> None:
    api.stop_reason = stop_reason
    with pytest.raises(Unavailable) as raised:
        await CATEGORIZER.categorize(["dentist"])
    assert raised.value.code == "agent_unavailable"


@pytest.mark.parametrize(
    ("status", "code"), [(429, "agent_busy"), (500, "agent_unavailable")]
)
async def test_api_errors(api: Api, status: int, code: str) -> None:
    api.status = status
    with pytest.raises(Unavailable) as raised:
        await CATEGORIZER.categorize(["dentist"])
    assert raised.value.code == code


async def test_the_local_sample_uses_keywords() -> None:
    titles = ["RDV Kiné", "Vol Paris-Rome", "Volley", "Dr Martin", "Budget"]
    assert await SampleAppointmentCategorizer().categorize(titles) == [
        AppointmentCategory.PHYSIOTHERAPIST,
        AppointmentCategory.TRAVEL,
        None,
        AppointmentCategory.DOCTOR,
        None,
    ]
