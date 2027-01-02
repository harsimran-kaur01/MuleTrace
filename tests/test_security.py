"""Each test plays an attacker."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.security import accounts, guard
from backend.services import gate, services


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    services.open(tmp_path)
    services.accounts.failures.clear()
    guard.recent.clear()


def signed_in(client=None):
    client = client or TestClient(app)
    session = client.post("/api/auth/guest").json()
    client.headers["x-csrf-token"] = session["csrf"]
    return client


def first_alert(client):
    return client.get("/api/alerts").json()["items"][0]["id"]


@pytest.mark.parametrize(
    "path",
    ["/api/alerts", "/api/cases/ac-00000000", "/api/model", "/api/security/audit"],
)
def test_private_data_needs_a_session(path):
    assert TestClient(app).get(path).status_code == 401


def test_sql_injection_is_just_text():
    client = TestClient(app)
    bad = {"username": "admin' OR '1'='1", "password": "x"}
    assert client.post("/api/auth/login", json=bad).status_code == 422
    assert (
        client.post(
            "/api/auth/login", json={"username": "admin", "password": "' OR 1=1 --"}
        ).status_code
        == 401
    )
    client = signed_in(client)
    account = first_alert(client)
    note = "'); DROP TABLE decisions; --"
    client.post(
        f"/api/cases/{account}/decision", json={"action": "freeze", "note": note}
    )
    assert client.get(f"/api/cases/{account}").json()["history"][0]["note"] == note
    assert client.get("/api/cases/ac-1'%20OR%201=1").status_code == 422


def test_script_in_a_note_is_stored_as_data_and_csp_forbids_inline_script():
    client = signed_in()
    account = first_alert(client)
    note = "<img src=x onerror=alert(1)>"
    client.post(
        f"/api/cases/{account}/decision", json={"action": "freeze", "note": note}
    )
    response = client.get(f"/api/cases/{account}")
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["history"][0]["note"] == note
    policy = client.get("/").headers["content-security-policy"]
    assert "script-src 'self';" in policy and "unsafe" not in policy


def test_forged_requests_are_refused():
    client = signed_in()
    account = first_alert(client)
    url, body = f"/api/cases/{account}/decision", {"action": "freeze"}
    token = client.headers.pop("x-csrf-token")
    assert client.post(url, json=body).status_code == 403
    assert (
        client.post(url, json=body, headers={"x-csrf-token": "guess"}).status_code
        == 403
    )
    good = {"x-csrf-token": token}
    assert (
        client.post(
            url, json=body, headers={**good, "origin": "https://evil.example"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            url, content="action=freeze", headers={**good, "content-type": "text/plain"}
        ).status_code
        == 415
    )
    assert (
        client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    )


def test_session_cookie_is_locked_down_and_ends_on_logout():
    client = TestClient(app)
    response = client.post("/api/auth/guest")
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    token = client.cookies[guard.COOKIE]
    assert (
        client.post(
            "/api/auth/logout", headers={"x-csrf-token": response.json()["csrf"]}
        ).status_code
        == 200
    )
    client.cookies.set(guard.COOKIE, token)  # replaying the old cookie
    assert client.get("/api/alerts").status_code == 401


def test_passwords_are_hashed_and_guessing_locks_the_account():
    client = TestClient(app)
    who = {"username": "priya", "password": "correct horse battery"}
    assert client.post("/api/auth/register", json=who).status_code == 200
    stored = (
        sqlite3.connect(services.accounts.path)
        .execute("SELECT * FROM users")
        .fetchall()
    )
    assert who["password"] not in str(stored)
    codes = [
        client.post("/api/auth/login", json={**who, "password": "nope"}).status_code
        for _ in range(accounts.LOCK_AFTER)
    ]
    assert set(codes) == {401}
    assert client.post("/api/auth/login", json=who).status_code == 429
    assert (
        client.post("/api/auth/register", json={**who, "username": "admin"}).status_code
        == 409
    )


def test_users_cannot_see_each_others_decisions():
    one, two = signed_in(), signed_in()
    account = first_alert(one)
    one.post(
        f"/api/cases/{account}/decision", json={"action": "freeze", "note": "mine"}
    )
    assert two.get(f"/api/cases/{account}").json()["history"] == []


def test_only_an_admin_can_change_the_live_model():
    assert signed_in().post("/api/model/promote").status_code == 403


def test_a_poisoned_candidate_is_blocked():
    live = {"stopped_share": 0.9, "honest_frozen": 7}
    assert gate(live, {"stopped_share": 0.91, "honest_frozen": 8})["passed"]
    assert not gate(live, {"stopped_share": 0.6, "honest_frozen": 7})["passed"]
    assert not gate(live, {"stopped_share": 0.9, "honest_frozen": 40})["passed"]


def test_editing_the_audit_log_is_detected():
    client = signed_in()
    account = first_alert(client)
    for action in ("freeze", "release", "freeze"):
        client.post(f"/api/cases/{account}/decision", json={"action": action})
    assert client.get("/api/security/audit").json()["intact"]
    with sqlite3.connect(services.store.path) as db:
        db.execute("UPDATE decisions SET action = 'freeze' WHERE id = 2")
    assert client.get("/api/security/audit").json() == {
        "intact": False,
        "entries": 1,
        "broken_at": 2,
    }


def test_oversized_and_flooding_requests():
    client = signed_in()
    assert client.post("/api/model/train", json={"pad": "x" * 20000}).status_code == 413
    codes = [
        client.post("/api/nothing").status_code for _ in range(guard.LIMITS["post"] + 1)
    ]
    assert codes[-1] == 429
    # a made-up X-Forwarded-For does not buy a fresh allowance
    assert (
        client.post(
            "/api/nothing", headers={"x-forwarded-for": "203.0.113.9"}
        ).status_code
        == 429
    )


def test_usernames_ignore_capitals():
    client = TestClient(app)
    password = "correct horse battery"
    made = client.post(
        "/api/auth/register", json={"username": "Harsimrannnn", "password": password}
    )
    assert made.status_code == 200 and made.json()["name"] == "harsimrannnn"
    assert (
        client.post(
            "/api/auth/login", json={"username": "HARSIMRANNNN", "password": password}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/register", json={"username": "Admin", "password": password}
        ).status_code
        == 409
    )


def test_pages_do_not_wait_for_slow_jobs():
    client = signed_in()
    client.get("/api/alerts")
    with services.heavy:  # a stress test or training run is in progress
        assert client.get("/api/alerts").status_code == 200
        assert client.get("/api/model").status_code == 200
