"""Discussions with the agent, over HTTP."""

# system imports
import json
from typing import Any

# third-party imports
import pytest

# local imports
from tests.support import (
    SYMPTOM,
    Browser,
    FakeInvestigator,
    make_app,
)

PATH = "/investigations"


@pytest.fixture
def agent() -> FakeInvestigator:
    return FakeInvestigator()


@pytest.fixture
def app(agent: FakeInvestigator) -> Any:
    return make_app(investigator=agent)


def start(browser: Browser) -> dict[str, Any]:
    entry = browser.add(**SYMPTOM).json()
    body = {"entry_id": entry["id"], "question": "Why?"}
    response = browser.call("POST", PATH, json=body)
    assert response.status_code == 201, response.text
    found: dict[str, Any] = response.json()
    return found


def answer(browser: Browser, investigation: dict[str, Any]) -> list[dict[str, Any]]:
    response = browser.call("POST", f"{PATH}/{investigation['id']}/answers")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in response.text.splitlines()]


def test_from_a_symptom_to_branches(app: Any) -> None:
    marie = Browser(app).sign_in("Marie")
    marie.consent("ai_analysis")
    assert marie.call("GET", "/session").json()["investigations_enabled"] is True
    started = start(marie)
    assert started["turns"][0]["answer"] is None
    lines = answer(marie, started)
    assert [line["type"] for line in lines] == ["thought", "step", "text", "done"]
    path = f"{PATH}/{started['id']}"
    assert marie.call("GET", path).json() == lines[-1]["investigation"]

    chosen = {"turn_id": "turn_1", "options": [0, 1]}
    explored = marie.call("POST", f"{path}/branches", json=chosen)
    assert [turn["option"] for turn in explored.json()["turns"]] == [
        None,
        "Tendinopathy",
        "Meniscus",
    ]
    answer(marie, started)
    question = {"turn_id": "turn_2", "question": "And sport?"}
    asked = marie.call("POST", f"{path}/questions", json=question).json()
    assert asked["turns"][3]["parent_id"] == "turn_2"

    answer(marie, started)
    merge = {"turn_id": "turn_2", "into": ["turn_3"]}
    merged = marie.call("POST", f"{path}/merges", json=merge)
    assert merged.status_code == 201
    turn = merged.json()["turns"][4]
    assert (turn["parent_id"], turn["merged_id"]) == ("turn_3", "turn_2")
    question["turn_id"] = "turn_4"
    refused = marie.call("POST", f"{path}/questions", json=question)
    assert refused.json()["error"]["code"] == "branch_set_aside"

    [item] = marie.call("GET", PATH).json()
    assert (item["question"], item["turn_count"]) == ("Why?", 5)
    assert "created_by" not in str(asked)
    assert marie.call("DELETE", f"/entries/{started['id']}").status_code == 204
    assert marie.call("GET", PATH).json() == []


def test_a_failure_is_told_in_a_line(app: Any, agent: FakeInvestigator) -> None:
    marie = Browser(app).sign_in("Marie")
    marie.consent("ai_analysis")
    started = start(marie)
    agent.fails = True
    assert answer(marie, started) == [{"type": "error", "code": "agent_unavailable"}]


def test_needs_the_ai_consent(app: Any) -> None:
    marie = Browser(app).sign_in("Marie")
    entry = marie.add(**SYMPTOM).json()
    body = {"entry_id": entry["id"], "question": "Why?"}
    refused = marie.call("POST", PATH, json=body)
    assert refused.json()["error"]["code"] == "ai_consent_required"
    marie.consent("ai_analysis")
    started = start(marie)
    marie.consent("ai_analysis", granted=False)
    path = f"{PATH}/{started['id']}"
    for action, content in {
        "answers": None,
        "branches": {"turn_id": "turn_1", "options": [0]},
        "questions": {"turn_id": "turn_1", "question": "Why?"},
        "merges": {"turn_id": "turn_2", "into": ["turn_3"]},
    }.items():
        assert marie.call("POST", f"{path}/{action}", json=content).status_code == 403
    assert marie.call("GET", path).status_code == 200  # what is stored stays readable


def test_belongs_to_its_user(app: Any) -> None:
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    marie.consent("ai_analysis")
    paul.consent("ai_analysis")
    started = start(marie)
    answer(marie, started)
    path = f"{PATH}/{started['id']}"
    assert paul.call("GET", PATH).json() == []
    assert paul.call("GET", path).status_code == 404
    assert paul.call("POST", f"{path}/answers").status_code == 404
    for action, content in {
        "branches": {"turn_id": "turn_1", "options": [0]},
        "questions": {"turn_id": "turn_1", "question": "Why?"},
        "merges": {"turn_id": "turn_2", "into": ["turn_3"]},
    }.items():
        assert paul.call("POST", f"{path}/{action}", json=content).status_code == 404
    entry = marie.add(**SYMPTOM).json()
    body = {"entry_id": entry["id"], "question": "Why?"}
    assert paul.call("POST", PATH, json=body).status_code == 404


def test_says_when_the_agent_is_not_set_up() -> None:
    marie = Browser(make_app()).sign_in("Marie")
    marie.consent("ai_analysis")
    assert marie.call("GET", "/session").json()["investigations_enabled"] is False
    entry = marie.add(**SYMPTOM).json()
    body = {"entry_id": entry["id"], "question": "Why?"}
    refused = marie.call("POST", PATH, json=body)
    assert refused.json()["error"]["code"] == "agent_disabled"


def test_a_branch_becomes_one_note(app: Any, agent: FakeInvestigator) -> None:
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    marie.consent("ai_analysis")
    paul.consent("ai_analysis")
    started = start(marie)
    path = f"{PATH}/{started['id']}"
    draft_path = f"{path}/note-draft"
    end = {"turn_id": "turn_1"}
    early = marie.call("POST", draft_path, json=end)
    assert early.status_code == 404  # no answer yet

    answer(marie, started)
    before = marie.call("GET", "/entries").json()["total"]
    draft = marie.call("POST", draft_path, json=end).json()
    assert (draft["name"], draft["turn_id"]) == ("Knee: summary", "turn_1")
    assert draft["investigation_ids"] == [started["id"]]
    assert (len(draft["symptom_ids"]), draft["note_id"]) == (1, None)
    assert marie.call("GET", "/entries").json()["total"] == before  # not saved
    assert paul.call("POST", draft_path, json=end).status_code == 404

    del draft["note_id"]
    note = {"kind": "note", **draft, "description": "Checked. " * 500}
    saved = marie.call("POST", "/entries", json=note)
    assert saved.status_code == 201, saved.text
    assert saved.json()["turn_id"] == "turn_1"
    again = marie.call("POST", "/entries", json=note)
    assert again.json()["error"]["code"] == "note_exists"

    # The branch goes on: its note is the same one, to update.
    question = {"turn_id": "turn_1", "question": "And sport?"}
    marie.call("POST", f"{path}/questions", json=question)
    answer(marie, started)
    refused = marie.call("POST", draft_path, json=end)
    assert refused.status_code == 422  # not where the branch ends any more
    further = marie.call("POST", draft_path, json={"turn_id": "turn_2"}).json()
    assert further["note_id"] == saved.json()["id"]
    del further["note_id"]
    updated = marie.call(
        "PUT", f"/entries/{saved.json()['id']}", json={"kind": "note", **further}
    )
    assert updated.status_code == 200, updated.text

    # A fork: the other branch has its own note.
    marie.call("POST", f"{path}/questions", json=question)
    answer(marie, started)
    other = marie.call("POST", draft_path, json={"turn_id": "turn_3"}).json()
    assert other["note_id"] is None
    del other["note_id"]
    assert marie.call("POST", "/entries", json={"kind": "note", **other}).is_success

    marie.call("DELETE", f"/entries/{started['id']}")
    kept = marie.call("GET", "/entries?kind=note").json()["items"]
    assert [(n["investigation_ids"], bool(n["turn_id"])) for n in kept] == [
        ([], True),
        ([], True),
    ]


def test_a_note_draft_needs_the_ai_consent(app: Any, agent: FakeInvestigator) -> None:
    marie = Browser(app).sign_in("Marie")
    marie.consent("ai_analysis")
    started = start(marie)
    answer(marie, started)
    marie.consent("ai_analysis", granted=False)
    path = f"{PATH}/{started['id']}/note-draft"
    refused = marie.call("POST", path, json={"turn_id": "turn_1"})
    assert refused.json()["error"]["code"] == "ai_consent_required"
    assert agent.summarized == []
