"""The same journeys on a real Postgres. Needs TEST_DATABASE_URL."""

# system imports
import asyncio
import base64
import os
from datetime import date, timedelta
from typing import Any

# third-party imports
import pytest
from asyncpg import RaiseError

from app.adapters.outbound.encryption import MasterKeys
from app.adapters.outbound.postgres.connection import (
    connect,
    create_engine,
    normalize_dsn,
)
from app.adapters.outbound.postgres.migrate import migrate, migration_dsn
from app.adapters.outbound.postgres.rewrap import rewrap
from app.adapters.outbound.postgres.stores import PostgresIdentityRepository

# local imports
from app.domain.ai import Tokens
from app.domain.calendar import CalendarEvent
from tests.support import (
    AI_KEY,
    SYMPTOM,
    T0,
    TRACKER_KEY,
    Browser,
    FakeCalendar,
    FakeClock,
    FakeEmbedder,
    FakeReader,
    FakeTracker,
    make_app,
    png,
)

DSN = os.environ.get("TEST_DATABASE_URL", "")
TABLES = (
    "identity.accounts, identity.sessions, identity.consents, "
    "identity.export_tickets, identity.security_events, health.twins, "
    "health.records, health.trackers, "
    "health.calendars, health.document_chunks, ops.rate_limits, dotty.cooks"
)
KEY_1 = "1:" + base64.b64encode(b"k" * 32).decode()
KEY_2 = "2:" + base64.b64encode(b"n" * 32).decode()


def run(statement: str) -> list[Any]:
    async def go() -> list[Any]:
        async with connect(DSN) as conn:
            return list(await conn.fetch(statement))

    return asyncio.run(go())


@pytest.fixture
def app() -> Any:
    if not DSN:
        pytest.skip("TEST_DATABASE_URL is not set")
    asyncio.run(migrate(DSN))
    run(f"TRUNCATE {TABLES} CASCADE")
    return make_app(database_url=DSN)


def test_normalize_dsn_drops_libpq_only_options() -> None:
    dsn = "postgresql://u:p@host/db?sslmode=require&channel_binding=require"
    assert normalize_dsn(dsn) == "postgresql://u:p@host/db?sslmode=require"


def test_migrations_prefer_the_direct_connection() -> None:
    env = {"DATABASE_URL": "pooled", "DATABASE_URL_UNPOOLED": "direct"}
    assert migration_dsn(env) == "direct"
    assert migration_dsn({"DATABASE_URL": "pooled"}) == "pooled"
    assert migration_dsn({}) is None


@pytest.mark.postgres
def test_full_journey(app: Any) -> None:
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    entry = marie.add(**SYMPTOM).json()
    path = f"/entries/{entry['id']}"
    change = {**SYMPTOM, "severity": 8, "date_time": entry["date_time"]}
    assert marie.call("PUT", path, json=change).json()["severity"] == 8
    assert paul.call("PUT", path, json=change).status_code == 404
    assert paul.call("DELETE", path).status_code == 404
    assert paul.call("GET", "/entries").json()["total"] == 0

    assert marie.call("PUT", "/preferences", json={"language": "fr"}).is_success
    assert marie.call("GET", "/session").json()["language"] == "fr"
    assert paul.call("GET", "/session").json()["language"] == "en"
    assert marie.call("PUT", "/preferences", json={"body_model": "male"}).is_success
    assert marie.call("GET", "/session").json()["body_model"] == "male"
    assert marie.call(
        "PUT", "/preferences", json={"birth_date": "1980-05-17"}
    ).is_success
    assert marie.call("GET", "/session").json()["birth_date"] == "1980-05-17"
    assert paul.call("GET", "/session").json()["body_model"] == "female"
    change = {"unit_system": "imperial"}
    assert marie.call("PUT", "/preferences", json=change).is_success
    assert marie.call("GET", "/session").json()["unit_system"] == "imperial"
    assert paul.call("GET", "/session").json()["unit_system"] == "metric"

    marie.save_key()
    marie.call("PUT", "/ai/limit", json={"amount": 20})
    settings = marie.call("GET", "/ai").json()
    assert settings["key_ending"] == AI_KEY[-3:]
    assert settings["limit"] == {"amount": 20, "currency": "EUR"}
    assert paul.call("GET", "/ai").json() == {"key_ending": None, "limit": None}

    url = marie.call("POST", "/exports").json()["url"].removeprefix("/api")
    assert paul.call("GET", url).status_code == 404
    assert marie.call("GET", url).status_code == 200
    assert marie.call("GET", url).status_code == 404

    assert marie.call("DELETE", "/account").status_code == 204
    assert marie.call("GET", "/session").status_code == 401
    assert len(run("SELECT 1 FROM health.twins")) == 1
    assert run("SELECT 1 FROM health.records") == []
    assert len(run("SELECT 1 FROM identity.accounts")) == 1


@pytest.mark.postgres
async def test_tokens_add_up_by_month_and_go_with_the_account(app: Any) -> None:
    Browser(app).sign_in("Marie")
    [row] = await asyncio.to_thread(run, "SELECT id FROM identity.accounts")
    account_id = str(row["id"])
    keys = MasterKeys.parse(os.environ["MASTER_KEYS"])
    identities = PostgresIdentityRepository(create_engine(DSN), keys)
    december, january = date(2025, 12, 1), date(2026, 1, 1)
    await identities.add_ai_tokens(account_id, december, Tokens(1, 1))
    await asyncio.gather(
        *(
            identities.add_ai_tokens(account_id, january, Tokens(3_000_000_000, 2))
            for _ in range(3)
        )
    )
    assert await identities.ai_tokens(account_id, january) == Tokens(9_000_000_000, 6)
    await identities.purge_expired(T0)
    assert await identities.ai_tokens(account_id, december) == Tokens()
    assert await identities.ai_tokens(account_id, january) == Tokens(9_000_000_000, 6)
    await identities.delete(account_id)
    assert await identities.ai_tokens(account_id, january) == Tokens()


@pytest.mark.postgres
async def test_accounts_are_listed_with_their_dates(app: Any) -> None:
    for name in ("Marie", "Paul"):
        await asyncio.to_thread(Browser(app).sign_in, name)
    keys = MasterKeys.parse(os.environ["MASTER_KEYS"])
    found = await PostgresIdentityRepository(create_engine(DSN), keys).all()
    assert {account.name for account in found} == {"Marie", "Paul"}
    dates = {(account.created_at, account.last_sign_in_at) for account in found}
    assert dates == {(T0, T0)}


@pytest.mark.postgres
def test_deleting_an_entry_removes_the_links_to_it(app: Any) -> None:
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    condition = marie.add(kind="condition").json()["id"]
    assert paul.add(**SYMPTOM, condition_ids=[condition]).status_code == 404
    marie.add(**SYMPTOM, condition_ids=[condition])
    assert marie.call("DELETE", f"/entries/{condition}").status_code == 204
    items = marie.call("GET", "/entries").json()["items"]
    assert [item["condition_ids"] for item in items] == [[]]


@pytest.mark.postgres
def test_the_database_holds_no_readable_data_and_no_link(app: Any) -> None:
    marie = Browser(app).sign_in("Marie Curie")
    marie.add(**SYMPTOM)
    assert marie.save_key().is_success
    assert marie.call(
        "PUT", "/trackers/garmin", json={"api_key": TRACKER_KEY}
    ).is_success
    rows = [
        repr(dict(row))
        for table in TABLES.split(", ")
        for row in run(f"SELECT * FROM {table}")  # noqa: S608 (constant)
    ]
    content = " ".join(rows)
    for secret in (
        "Marie",
        "Curie",
        "left_knee",
        "marche",
        "symptom",
        "garmin",
        TRACKER_KEY,
        AI_KEY,
        "sign_in",
        "testclient",  # the address
    ):
        assert secret not in content
    twin_id = str(run("SELECT id FROM health.twins")[0]["id"])
    identity = [repr(dict(r)) for r in run("SELECT * FROM identity.accounts")]
    assert twin_id not in " ".join(identity)


@pytest.mark.postgres
def test_rate_limits_are_shared_through_the_database(app: Any) -> None:
    other_instance = make_app(database_url=DSN)
    codes = [
        Browser(instance).call("POST", "/auth/dev", json={"name": "M"}).status_code
        for instance in [app, other_instance] * 6
    ]
    assert codes == [204] * 10 + [429] * 2


@pytest.mark.postgres
def test_master_key_rotation(app: Any) -> None:
    Browser(app).sign_in("Marie").add(**SYMPTOM)
    both = MasterKeys.parse(f"{KEY_1};{KEY_2}")
    assert asyncio.run(rewrap(DSN, both)) == 4  # two are events
    assert asyncio.run(rewrap(DSN, both)) == 0
    only_new = Browser(make_app(database_url=DSN, master_keys=KEY_2)).sign_in("Marie")
    assert only_new.call("GET", "/entries").json()["total"] == 1
    events = only_new.call("POST", "/security-events/search", json={}).json()["items"]
    assert [event["kind"] for event in events[-2:]] == ["consent_granted", "sign_in"]


@pytest.mark.postgres
def test_tracker_sync_is_saved_whole_or_not_at_all(app: Any) -> None:
    clock, tracker = FakeClock(), FakeTracker()
    app = make_app(clock, tracker, database_url=DSN)
    marie = Browser(app).sign_in("Marie")
    path, body = "/trackers/garmin", {"api_key": TRACKER_KEY}
    assert marie.call("PUT", path, json=body).json()["key_ending"] == "xyz"
    assert marie.call("POST", f"{path}/sync").is_success
    assert run("SELECT count(*) FROM health.records")[0][0] == 366

    # The day still going on is updated, and the next one added.
    tracker.steps = 9000
    clock.tick(minutes=5)
    assert marie.call("POST", f"{path}/sync").is_success
    assert run("SELECT count(*) FROM health.records")[0][0] == 366

    # A sync that read the connection before it changed writes nothing.
    health = app.state.container.trackers._trackers
    twin_id = str(run("SELECT id FROM health.twins")[0]["id"])

    async def outdated() -> bool:
        stored = await health.connections(twin_id)
        first = await health.save_connections(twin_id, {}, stored.version)
        records = (await health.all(twin_id))[:1]
        again = await health.save_connections(
            twin_id, stored.connections, stored.version, added=records
        )
        new_row = await health.save_connections(twin_id, stored.connections, None)
        return first and not again and not new_row

    assert asyncio.run(outdated())
    assert marie.call("GET", path).json()["connected"] is False
    assert run("SELECT count(*) FROM health.records")[0][0] == 366
    assert marie.call("DELETE", "/account").status_code == 204
    assert run("SELECT 1 FROM health.trackers") == []


@pytest.mark.postgres
def test_calendar_sync_adds_removes_and_leaves_nothing_readable(app: Any) -> None:
    calendar = FakeCalendar()
    calendar.items = [
        CalendarEvent(id=f"event{n}", title="Kiné", date_time=T0 + timedelta(days=n))
        for n in range(3)
    ]
    marie = Browser(make_app(calendar=calendar, database_url=DSN)).sign_in("Marie")
    marie.consent("ai_analysis")
    marie.connect_calendar()
    assert marie.call("POST", "/calendar/sync").is_success
    entries = marie.call("GET", "/entries").json()["items"]
    assert len(entries) == 3
    assert FakeCalendar.address in entries[0]["calendar_url"]
    linked = [entries[0]["id"]]
    marie.add(kind="note", appointment_ids=linked)

    calendar.items = calendar.items[:2]
    assert marie.call("POST", "/calendar/sync").is_success
    assert run("SELECT count(*) FROM health.records")[0][0] == 3
    note = marie.call("GET", "/entries", params={"kind": "note"}).json()["items"][0]
    assert note["appointment_ids"] == []

    rows = [
        repr(dict(row))
        for table in TABLES.split(", ")
        for row in run(f"SELECT * FROM {table}")  # noqa: S608 (constant)
    ]
    for secret in ("event0", "Kiné", "refresh-code", FakeCalendar.address, "google"):
        assert secret not in " ".join(rows)
    assert marie.call("DELETE", "/account").status_code == 204
    assert run("SELECT 1 FROM health.calendars") == []


@pytest.mark.postgres
def test_chunks_are_unreadable_and_go_with_their_document(app: Any) -> None:
    app = make_app(database_url=DSN, reader=FakeReader(), embedder=FakeEmbedder())
    marie = Browser(app).sign_in("Marie")
    marie.consent("ai_analysis")
    content = png()
    document = marie.call(
        "POST",
        "/documents",
        json={"name": "IRM", "mime_type": "image/png", "sizes": [len(content)]},
    ).json()
    path = f"/documents/{document['id']}"
    assert marie.call("PUT", f"{path}/parts/0", content=content).status_code == 204
    assert marie.call("POST", f"{path}/completion").is_success
    assert marie.call("POST", f"{path}/text").json()["text_read"] is True

    search = marie.call(
        "POST", "/documents/search", json={"query": "knee", "ai": True}
    ).json()
    assert [item["document_id"] for item in search["items"]] == [document["id"]]
    [row] = run("SELECT * FROM health.document_chunks")
    assert str(row["document_id"]) == document["id"]
    assert "Ménisque".encode() not in row["blob"]

    assert marie.call("DELETE", path).status_code == 204
    assert run("SELECT * FROM health.document_chunks") == []


@pytest.mark.postgres
def test_security_events_cannot_change_and_go_with_the_account(app: Any) -> None:
    clock = FakeClock()
    app = make_app(clock, database_url=DSN)
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    page = marie.call("POST", "/security-events/search", json={"limit": 1}).json()
    assert page["total"] == 2
    assert [event["kind"] for event in page["items"]] == ["consent_granted"]
    for change in ("month = '2020-01-01'", "sealed = ''", "account_id = NULL"):
        with pytest.raises(RaiseError, match="cannot be changed"):
            run(f"UPDATE identity.security_events SET {change}")  # noqa: S608

    # Once per session, and again in the next one.
    good, marie.csrf = marie.csrf, "wrong"
    for _ in range(3):
        assert marie.add(**SYMPTOM).status_code == 403
    marie.csrf = good
    assert marie.call("POST", "/security-events/search", json={}).json()["total"] == 3
    marie.sign_in("Marie", consent=False)
    good, marie.csrf = marie.csrf, "wrong"
    assert marie.add(**SYMPTOM).status_code == 403
    marie.csrf = good
    assert marie.call("POST", "/security-events/search", json={}).json()["total"] == 5

    marie.sign_in("Marie", consent=False)
    assert marie.call("DELETE", "/account").status_code == 204
    kept = [r["account_id"] for r in run("SELECT * FROM identity.security_events")]
    assert (len(kept), kept.count(None)) == (3, 1)
    identities = app.state.container.admin._identities
    page, total = asyncio.run(identities.all_events(2, 0))
    assert total == 3
    assert [(owner is None, event.kind) for owner, event in page] == [
        (True, "account_deleted"),
        (False, "consent_granted"),
    ]
    [owner] = {found for found in kept if found}
    january = T0.date().replace(day=1)

    def count(**filters: Any) -> int:
        found, total = asyncio.run(identities.all_events(None, 0, **filters))
        assert len(found) == total
        return int(total)

    assert count() == 3
    assert count(owners=[str(owner)], first_month=january, last_month=january) == 2
    assert count(owners=[]) == 0
    assert count(first_month=january + timedelta(days=31)) == 0
    assert paul.call("POST", "/security-events/search", json={}).json()["total"] == 2

    clock.tick(days=366)
    Browser(app).sign_in("Paul", consent=False)
    assert run("SELECT count(*) FROM identity.security_events")[0][0] == 1


@pytest.mark.postgres
def test_signing_out_everywhere_ends_the_sessions_of_one_account(app: Any) -> None:
    here, there = Browser(app).sign_in("Marie"), Browser(app).sign_in("Marie")
    paul = Browser(app).sign_in("Paul")
    assert here.call("DELETE", "/sessions").status_code == 204
    assert there.call("GET", "/session").status_code == 401
    assert paul.call("GET", "/session").is_success
