"""Who may do what: sessions, CSRF, origins, ownership, consent, headers."""

# system imports
import logging
from typing import Any

# third-party imports
import pytest
from fastapi.routing import APIRoute

# local imports
from tests.support import ORIGIN, SYMPTOM, Browser, FakeClock, make_app

PUBLIC = {
    "/api/health",
    "/api/auth/config",
    "/api/auth/google/start",
    "/api/auth/google/callback",
    "/api/auth/dev",
}


def all_operations(app: Any) -> list[tuple[str, str]]:
    paths = app.openapi()["paths"]
    return [(m.upper(), p) for p, methods in paths.items() for m in methods]


def test_every_route_outside_the_public_list_needs_a_session() -> None:
    app = make_app()
    anonymous = Browser(app)
    operations = all_operations(app)
    assert {path for _, path in operations} >= PUBLIC
    private = [(m, p) for m, p in operations if p not in PUBLIC]
    assert len(private) >= 14
    for method, path in private:
        url = path.replace("{entry_id}", "0" * 32).replace("{ticket}", "x")
        url = url.replace("{source}", "garmin")
        response = anonymous.call(method, url.removeprefix("/api"), json={})
        assert response.status_code == 401, (method, path)
        assert response.json()["error"]["code"] == "authentication_required"


def test_every_route_is_in_the_contract() -> None:
    hidden = [
        r.path
        for r in make_app().routes
        if isinstance(r, APIRoute) and not r.include_in_schema
    ]
    assert hidden == []


def test_a_user_cannot_reach_another_users_entries() -> None:
    app = make_app()
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    entry = marie.add(**SYMPTOM).json()
    path = f"/entries/{entry['id']}"
    change = {**SYMPTOM, "severity": 9, "date_time": entry["date_time"]}

    assert paul.call("GET", "/entries").json() == {"items": [], "total": 0}
    stolen_update = paul.call("PUT", path, json=change)
    stolen_delete = paul.call("DELETE", path)
    missing = paul.call("DELETE", f"/entries/{'0' * 32}")
    assert stolen_update.status_code == stolen_delete.status_code == 404
    assert stolen_delete.json() == missing.json()  # same answer for "not yours"
    assert marie.call("GET", "/entries").json()["items"] == [entry]


def test_a_user_cannot_use_another_users_export_link() -> None:
    app = make_app()
    marie, paul = Browser(app).sign_in("Marie"), Browser(app).sign_in("Paul")
    url = marie.call("POST", "/exports").json()["url"].removeprefix("/api")
    assert paul.call("GET", url).status_code == 404
    assert marie.call("GET", url).status_code == 200


def test_changes_need_the_csrf_token() -> None:
    browser = Browser(make_app()).sign_in()
    good, browser.csrf = browser.csrf, "wrong"
    refused = browser.add(**SYMPTOM)
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "bad_csrf_token"
    browser.csrf = good
    assert browser.add(**SYMPTOM).status_code == 201


@pytest.mark.parametrize("origin", ["https://evil.example", "null", ""])
def test_changes_from_another_origin_are_refused(origin: str) -> None:
    browser = Browser(make_app()).sign_in()
    response = browser.call(
        "POST", "/auth/dev", json={"name": "x"}, headers={"Origin": origin}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "bad_origin"


def test_cross_origin_callers_get_no_cors_grant() -> None:
    response = Browser(make_app()).http.options(
        "/api/entries",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in response.headers


def test_unknown_hosts_are_refused() -> None:
    response = Browser(make_app()).call(
        "GET", "/health", headers={"Host": "evil.example"}
    )
    assert response.status_code == 400


def test_security_headers_are_on_every_response() -> None:
    browser = Browser(make_app())
    for path in ("/health", "/entries", "/missing"):
        headers = browser.call("GET", path).headers
        assert headers["Cache-Control"] == "no-store"
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert "max-age=31536000" in headers["Strict-Transport-Security"]


def test_session_cookie_is_out_of_reach_of_scripts() -> None:
    browser = Browser(make_app())
    cookie = browser.call("POST", "/auth/dev", json={"name": "M"}).headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie


def test_deployed_cookies_are_secure_and_docs_are_off() -> None:
    app = make_app(
        vercel=True,
        auth_dev_login=False,
        app_url="https://corpus.example",
        database_url="postgresql://u:p@localhost/x?sslmode=require",
        google_client_id="id",
        google_client_secret="secret",
    )
    assert app.docs_url is None and app.openapi_url is None
    cookies = app.state.container.cookies
    assert cookies.session_name == "__Host-corpus-session"


def test_sign_out_kills_the_session_server_side() -> None:
    browser = Browser(make_app()).sign_in()
    stolen = dict(browser.http.cookies)
    assert browser.call("DELETE", "/session").status_code == 204
    browser.http.cookies.update(stolen)
    assert browser.call("GET", "/session").status_code == 401


def test_session_expires_when_idle() -> None:
    clock = FakeClock()
    browser = Browser(make_app(clock)).sign_in()
    clock.tick(minutes=50)
    assert browser.call("GET", "/session").status_code == 200
    clock.tick(minutes=50)  # still active: the previous call counted
    assert browser.call("GET", "/session").status_code == 200
    clock.tick(minutes=61)
    assert browser.call("GET", "/session").status_code == 401


def test_health_data_needs_consent_and_withdrawal_blocks_it_again() -> None:
    browser = Browser(make_app()).sign_in(consent=False)
    assert browser.add(**SYMPTOM).json()["error"]["code"] == "consent_required"
    assert browser.call("GET", "/entries").status_code == 403
    browser.consent("health_storage")
    assert browser.add(**SYMPTOM).status_code == 201
    browser.consent("health_storage", granted=False)
    assert browser.call("GET", "/entries").status_code == 403
    assert browser.call("POST", "/exports").status_code == 201  # still one's own data


def test_sign_in_is_rate_limited() -> None:
    browser = Browser(make_app())
    codes = [
        browser.call("POST", "/auth/dev", json={"name": "M"}).status_code
        for _ in range(11)
    ]
    assert codes == [204] * 10 + [429]


@pytest.mark.parametrize(
    ("method", "path", "allowed"),
    [("POST", "/exports", 5), ("POST", "/medications/search", 30)],
)
def test_sensitive_routes_are_rate_limited(
    method: str, path: str, allowed: int
) -> None:
    browser = Browser(make_app()).sign_in()
    body = {"query": "doliprane"} if "search" in path else None
    codes = [
        browser.call(method, path, json=body).status_code for _ in range(allowed + 1)
    ]
    assert codes[-2] < 300
    assert codes[-1] == 429


def test_oversized_bodies_are_refused() -> None:
    browser = Browser(make_app()).sign_in()
    response = browser.add(kind="note", text="x" * 70_000)
    assert response.status_code == 413


def test_logs_hold_no_personal_or_health_data(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    browser = Browser(make_app()).sign_in("Marie Curie")
    browser.add(**SYMPTOM)
    browser.call("DELETE", "/session")
    events = [r.message for r in caplog.records if r.name == "corpus.security"]
    assert any('"sign_in"' in event for event in events)
    assert any('"sign_out"' in event for event in events)
    text = " ".join(events)
    assert "Curie" not in text and "left_knee" not in text


def test_unexpected_errors_say_nothing(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    app = make_app()
    browser = Browser(app).sign_in()

    async def broken(*_: Any, **__: Any) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(app.state.container.twins, "metrics", broken)
    response = browser.call("GET", "/metrics")
    assert response.status_code == 500
    assert response.json() == {"error": {"code": "internal_error"}}
    assert response.headers["X-Correlation-ID"] in caplog.text
    assert "secret detail" not in caplog.text


def test_origin_constant_matches_the_default_app_url() -> None:
    assert make_app().state.container.settings.app_url == ORIGIN
