"""The OpenRouter key of a user, its cost, and the limit of the month."""

# system imports
from typing import Any

# third-party imports
import pytest

# local imports
from app.adapters.inbound.dependencies import current_access
from app.domain.ai import Tokens
from app.domain.records import DocumentText, DocumentType
from tests.api.test_documents import read, upload
from tests.support import (
    AI_KEY,
    SYMPTOM,
    Browser,
    FakeClock,
    FakeOpenRouter,
    FakeRates,
    FakeReader,
    make_app,
)


class PaidReader(FakeReader):
    """Uses the AI of the caller, like the real one."""

    def __init__(self) -> None:
        super().__init__()
        self.keys: list[str] = []

    async def read(self, mime_type: DocumentType, files: list[bytes]) -> DocumentText:
        access = current_access()
        access.check()
        self.keys.append(access.key)
        await access.record(Tokens(1000, 20), cost_usd=0.5)
        return await super().read(mime_type, files)


@pytest.fixture
def openrouter() -> FakeOpenRouter:
    return FakeOpenRouter()


def code(response: Any) -> str:
    return str(response.json()["error"]["code"])


def test_a_key_is_checked_then_never_shown(openrouter: FakeOpenRouter) -> None:
    marie = Browser(make_app(openrouter=openrouter)).sign_in(consent=False)
    assert marie.call("GET", "/ai").json() == {"key_ending": None, "limit": None}
    assert marie.call("GET", "/session").json()["agent"] == "sample"
    assert marie.save_key().status_code == 204
    settings = marie.call("GET", "/ai")
    assert settings.json()["key_ending"] == AI_KEY[-3:]
    assert AI_KEY not in settings.text + marie.call("GET", "/session").text
    assert marie.call("GET", "/session").json()["agent"] == "claude"
    assert marie.call("DELETE", "/ai/key").status_code == 204
    assert marie.call("GET", "/ai").json()["key_ending"] is None
    assert code(marie.call("GET", "/ai/usage")) == "ai_key_missing"


def test_a_bad_key_is_not_kept(openrouter: FakeOpenRouter) -> None:
    marie = Browser(make_app(openrouter=openrouter)).sign_in()
    openrouter.refused.add("refused-key-refused-key")
    openrouter.managers.add("manager-key-manager-key")
    for key in ("refused-key-refused-key", "manager-key-manager-key"):
        refused = marie.save_key(key)
        assert (refused.status_code, code(refused)) == (403, "ai_key_refused")
        assert key not in refused.text
    for key in ("short", "with a space in the middle", "line\nbreak-line-break-line"):
        assert marie.save_key(key).status_code == 422
    assert marie.call("GET", "/ai").json()["key_ending"] is None


def test_each_user_has_their_own_key(openrouter: FakeOpenRouter) -> None:
    reader = PaidReader()
    app = make_app(openrouter=openrouter, reader=reader)
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    for user in (marie, paul):
        user.consent("ai_analysis")
    marie.save_key("key-of-marie-key-of-marie")
    marie.call("PUT", "/ai/limit", json={"amount": 5})
    assert paul.call("GET", "/ai").json() == {"key_ending": None, "limit": None}
    assert read(marie, upload(marie)["id"]).status_code == 200
    # Right after hers, in the same process: her key must not be used.
    assert code(read(paul, upload(paul)["id"])) == "ai_key_missing"
    paul.save_key("key-of-paul-key-of-paul")
    assert paul.call("GET", "/ai/usage").json()["input_tokens"] == 0
    assert read(paul, upload(paul)["id"]).status_code == 200
    assert reader.keys == ["key-of-marie-key-of-marie", "key-of-paul-key-of-paul"]


def test_the_usage_of_the_month_is_in_the_chosen_currency(
    openrouter: FakeOpenRouter,
) -> None:
    clock = FakeClock()
    app = make_app(clock, openrouter=openrouter, reader=PaidReader())
    marie = Browser(app).sign_in()
    marie.consent("ai_analysis")
    marie.save_key()
    openrouter.spent = 3.0
    assert marie.call("PUT", "/ai/limit", json={"amount": 20}).status_code == 204
    for _ in range(2):
        read(marie, upload(marie)["id"])
    assert marie.call("GET", "/session").json()["currency"] == "EUR"
    assert marie.call("GET", "/ai/usage").json() == {
        "month": "2026-01-01",
        "currency": "EUR",
        "spent": 1.5,
        "limit": 20,
        "input_tokens": 2000,
        "output_tokens": 40,
    }
    assert marie.call("PUT", "/preferences", json={"currency": "USD"}).is_success
    usage = marie.call("GET", "/ai/usage").json()
    assert (usage["spent"], usage["limit"]) == (3.0, 40)
    limit = marie.call("GET", "/ai").json()["limit"]
    assert limit == {"amount": 20, "currency": "EUR"}  # as it was typed

    clock.tick(days=20)
    marie.sign_in()
    assert marie.call("GET", "/ai/usage").json()["input_tokens"] == 0


def test_nothing_is_asked_to_the_ai_over_the_limit(openrouter: FakeOpenRouter) -> None:
    reader, rates = PaidReader(), FakeRates()
    marie = Browser(make_app(openrouter=openrouter, reader=reader, rates=rates))
    marie.sign_in()
    marie.consent("ai_analysis")
    marie.save_key()
    marie.add(**SYMPTOM)
    marie.call("PUT", "/ai/limit", json={"amount": 10})
    openrouter.spent = 20.0  # 10 euros
    document_id = upload(marie)["id"]
    assert code(read(marie, document_id)) == "ai_limit_reached"
    analysis = marie.call("POST", "/analyses", json={"language": "fr"})
    assert code(analysis) == "ai_limit_reached"
    search = marie.call("POST", "/documents/search", json={"query": "knee", "ai": True})
    assert code(search) == "ai_limit_reached"
    words = marie.call("POST", "/documents/search", json={"query": "knee", "ai": False})
    assert words.status_code == 200

    # Not knowing what was spent is no reason to go over the limit.
    openrouter.down = True
    assert code(read(marie, document_id)) == "openrouter_unavailable"
    openrouter.down = False

    # Without a rate, 10 euros count as 10 dollars.
    rates.down = True
    openrouter.spent = 10.0
    assert code(read(marie, document_id)) == "ai_limit_reached"
    assert code(marie.call("GET", "/ai/usage")) == "exchange_rate_unavailable"
    openrouter.spent = 9.0
    assert read(marie, document_id).status_code == 200
    assert len(reader.keys) == 1

    openrouter.spent = 20.0
    marie.call("PUT", "/ai/limit", json={"amount": None})
    assert read(marie, upload(marie)["id"]).status_code == 200


@pytest.mark.parametrize("amount", [0, -1, 1e9, "NaN", "Infinity"])
def test_invalid_limits_are_refused(amount: Any) -> None:
    marie = Browser(make_app()).sign_in()
    refused = marie.call("PUT", "/ai/limit", json={"amount": amount})
    assert refused.status_code == 422


def test_erasing_the_account_forgets_the_key_and_the_usage(
    openrouter: FakeOpenRouter,
) -> None:
    app = make_app(openrouter=openrouter, reader=PaidReader())
    marie = Browser(app).sign_in()
    marie.consent("ai_analysis")
    marie.save_key()
    read(marie, upload(marie)["id"])
    assert marie.call("DELETE", "/account").status_code == 204
    marie = Browser(app).sign_in()
    assert marie.call("GET", "/ai").json()["key_ending"] is None
    marie.save_key()
    assert marie.call("GET", "/ai/usage").json()["input_tokens"] == 0
