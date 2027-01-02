import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.detection.features import payment_features
from backend.detection.money import cashed, replay
from backend.investigation.feed import rings
from backend.main import app
from backend.security import guard
from backend.services import services
from backend.simulation import scams, world as sim

TACTIC = {
    **scams.CARELESS,
    "pieces": 3,
    "wait_minutes": 120,
    "mule_type": "old",
    "camouflage": 3,
}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    services.open(tmp_path_factory.mktemp("data"))  # never touch real decisions
    guard.recent.clear()
    client = TestClient(app)
    client.headers["x-csrf-token"] = client.post("/api/auth/guest").json()["csrf"]
    return client


def test_features_never_look_into_the_future():
    data = pd.concat([sim.build_honest(), scams.make_scams(TACTIC, 20, seed=1)])
    data = data.sort_values("minute", kind="stable").reset_index(drop=True)
    cut = len(data) // 2
    pos, x = payment_features(data)
    early_pos, early_x = payment_features(data.iloc[:cut])
    np.testing.assert_array_equal(pos[pos < cut], early_pos)
    np.testing.assert_allclose(x[pos < cut], early_x)


def test_fast_attack_matches_full_recompute(client):
    world = services.test_world
    fraud, _, x, unaffected = world.attack(TACTIC, seed=2)
    full = pd.concat([world.honest.assign(scam=-1), fraud], ignore_index=True)
    full = full.sort_values("minute", kind="stable").reset_index(drop=True)
    _, full_x = payment_features(full)
    fast = np.vstack([world.x[unaffected], x])
    assert len(fast) == len(full_x)
    order = lambda a: a[np.lexsort(a.T[::-1])]
    np.testing.assert_allclose(order(fast), order(full_x), rtol=1e-5)


def test_money_is_never_created_and_freezing_stops_it():
    fraud = scams.make_scams({**scams.CARELESS, "hops": 1, "pieces": 3}, 1, seed=4)
    free = replay(fraud, set())
    assert 0 < cashed(free) <= sum(h["amount"] for h in free if h["victim"])
    first = next(h for h in free if not h["victim"])
    assert cashed(replay(fraud, {(first["from"], first["minute"])})) == 0


def test_investigation_workflow(client):
    items = client.get("/api/alerts").json()["items"]
    assert len(items) > 20 and all(
        a["status"] == "open" and a["signal"] and a["ring"] >= 1 for a in items
    )
    ids = [a["id"] for a in items]
    case = client.get(f"/api/cases/{ids[0]}").json()
    assert case["reasons"] and case["timeline"] and "truth" not in case  # no peeking
    assert client.post("/api/model/train").status_code == 409
    for account in ids[:6]:
        action = "freeze" if services.feed.is_mule(account) else "release"
        assert (
            client.post(
                f"/api/cases/{account}/decision", json={"action": action}
            ).status_code
            == 200
        )
    assert client.get(f"/api/cases/{ids[0]}").json()["truth"] in {"mule", "honest"}
    report = client.post("/api/model/train").json()
    assert 0 <= report["candidate"]["stopped_share"] <= 1 and "passed" in report["gate"]
    assert client.post("/api/model/reset").status_code == 200
    assert all(a["status"] == "open" for a in client.get("/api/alerts").json()["items"])


def test_rings_do_not_merge_through_shops():
    payments = pd.DataFrame(
        {"account": ["ac-1", "ac-2", "ac-3"], "payee": ["ac-2", "shop-9", "shop-9"]}
    )
    found = rings(payments, pd.Series({"ac-1": 5.0, "ac-2": 5.0, "ac-3": 1.0}))
    assert found["ac-1"] == found["ac-2"] == 1 and found["ac-3"] == 2


def test_bad_input_and_stress(client):
    assert client.get("/api/cases/ac-00000000").status_code == 404
    assert (
        client.post(
            "/api/stress/attack", json={"tactic": {**TACTIC, "pieces": 7}}
        ).status_code
        == 422
    )
    assert client.post("/api/stress/round", json={"tactic": TACTIC}).json()["after"]


def test_stricter_threshold_flags_fewer_accounts(client):
    points = client.get("/api/model/tradeoff").json()
    flagged = [p["flagged"] for p in points]
    assert flagged == sorted(flagged, reverse=True)
    assert all(
        0 <= p["stopped_share"] <= 1 and p["honest"] <= p["flagged"] for p in points
    )


def test_ring_decision_and_report(client):
    ring = client.get("/api/rings/1").json()
    assert ring["members"] and ring["links"]
    done = client.post("/api/rings/1/decision", json={"action": "freeze"}).json()[
        "decided"
    ]
    assert 0 < done <= len(ring["members"])
    assert all(
        m["status"] != "open" for m in client.get("/api/rings/1").json()["members"]
    )
    report = client.get(f"/api/cases/{ring['members'][0]['id']}/report")
    assert (
        "attachment" in report.headers["content-disposition"]
        and "SUSPICIOUS ACTIVITY REPORT" in report.text
    )
    assert client.get("/api/rings/99999").status_code == 404
    token = client.headers.pop("x-csrf-token")
    assert (
        client.post("/api/rings/1/decision", json={"action": "freeze"}).status_code
        == 403
    )
    client.headers["x-csrf-token"] = token
    assert TestClient(app).get("/api/rings/1").status_code == 401
