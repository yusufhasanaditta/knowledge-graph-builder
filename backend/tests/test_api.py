import time

import pytest
from starlette.websockets import WebSocketDisconnect

from app.demo.data import DEMO_SCRIPT
from app.store.sessions import get_live
from tests.conftest import H, PASSWORD, login


def test_login_and_csrf(client):
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "nope"}, headers=H).status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": PASSWORD}).status_code == 403  # no CSRF header
    r = login(client, "admin")
    assert "kgb_session" in r.headers["set-cookie"].lower() or client.cookies.get("kgb_session")
    assert "httponly" in r.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json()["role"] == "admin"
    assert r.headers["x-content-type-options"] == "nosniff"


def test_unauthenticated_blocked(client):
    client.cookies.clear()
    assert client.get("/api/sessions").status_code == 401


def test_historical_seeded_and_isolated(client):
    login(client, "viewer")
    titles = {s["title"] for s in client.get("/api/sessions").json()}
    assert {"Q3 Architecture Planning (Sep 10)", "Security Review (Sep 24)", "Sprint 12 Sync (Oct 1)"} <= titles
    assert "Partner Kickoff (Oct 5)" not in titles


def test_rbac(client):
    login(client, "viewer")
    r = client.post("/api/sessions", json={"title": "x", "consent_confirmed": True}, headers=H)
    assert r.status_code == 403
    login(client, "editor")
    assert client.post("/api/sessions", json={"title": "x"}, headers=H).status_code == 400  # consent required
    sid = client.post("/api/sessions", json={"title": "x", "consent_confirmed": True}, headers=H).json()["id"]
    assert client.delete(f"/api/sessions/{sid}", headers=H).status_code == 403
    login(client, "partner")  # other workspace: indistinguishable from missing
    assert client.get(f"/api/sessions/{sid}").status_code == 404
    assert client.get("/api/sessions/..%2F..%2Fusers").status_code == 404


def test_websocket_rejects_foreign_origin(client):
    login(client, "editor")
    sid = client.post("/api/sessions", json={"title": "ws", "consent_confirmed": True}, headers=H).json()["id"]
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": "https://evil.example",
                                                                    "cookie": f"kgb_session={client.cookies.get('kgb_session')}"}) as ws:
            ws.receive_json()
    cookie = f"kgb_session={client.cookies.get('kgb_session')}"
    with pytest.raises(WebSocketDisconnect):  # right origin, no cookie
        with client.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": "http://localhost:3000"}) as ws:
            ws.receive_json()
    with client.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": "http://localhost:3000", "cookie": cookie}) as ws:
        assert ws.receive_json()["type"] == "snapshot"
        ws.send_json({"type": "transcript", "speaker": "Sarah", "text": "We decided to use Kafka for the event pipeline.", "ts": 3})
        assert ws.receive_json()["type"] == "transcript"
        ws.send_json({"type": "flush"})
        for _ in range(6):  # status + graph_diff (order not guaranteed)
            msg = ws.receive_json()
            if msg["type"] == "graph_diff":
                break
        assert msg["type"] == "graph_diff" and msg["diff"]["added_nodes"]


@pytest.fixture(scope="module")
def demo(client):
    login(client, "editor")
    meta = client.post("/api/demo", json={"consent_confirmed": True}, headers=H).json()
    live = get_live("ws_default", meta["id"])
    live.replay_speed = 2000  # finish the scripted meeting in well under a second
    assert client.post(f"/api/sessions/{meta['id']}/replay", json={"action": "start"}, headers=H).status_code == 200
    for _ in range(100):
        snap = client.get(f"/api/sessions/{meta['id']}").json()
        if len([l for l in snap["transcript"] if l["source"] == "audio"]) == len(DEMO_SCRIPT):
            break
        time.sleep(0.1)
    time.sleep(0.3)
    return meta["id"]


def test_demo_builds_graph_and_flags_contradictions(client, demo):
    snap = client.get(f"/api/sessions/{demo}").json()
    labels = {n["label"] for n in snap["nodes"]}
    assert {"OAuth2 Migration", "Mobile Release", "Use PKCE for Mobile"} <= labels
    assert len(snap["action_items"]) >= 4
    assert any(a["owner"] == "Dev" and a["deadline"] == "Friday" for a in snap["action_items"])
    by_node = {c["conflicting_node_id"]: c for c in snap["contradictions"]}
    assert by_node["n_mobile_launch_date"]["severity"] == "high"
    assert "November 1" in by_node["n_mobile_launch_date"]["prior_claim"]
    assert "n_api_rate_limit_increase" in by_node
    # Partner workspace data must never be used as evidence.
    assert all("December" not in c["prior_claim"] for c in snap["contradictions"])
    assert len(snap["frames"]) == 3


def test_demo_redacts_pii(client, demo):
    snap = client.get(f"/api/sessions/{demo}").json()
    text = " ".join(l["text"] for l in snap["transcript"])
    assert "priya.k@example.com" not in text and "sk-test-51HxQ2" not in text
    assert "[REDACTED:EMAIL]" in text


def test_exports(client, demo):
    md = client.get(f"/api/sessions/{demo}/export?format=md")
    assert md.status_code == 200 and "## Action items" in md.text and "## Conflicts" in md.text
    assert client.get(f"/api/sessions/{demo}/export?format=pdf").content[:4] == b"%PDF"
    assert client.get(f"/api/sessions/{demo}/export?format=json").json()["meta"]["id"] == demo
    assert "Benchmark Redis" in client.get(f"/api/sessions/{demo}/export?format=csv").text


def test_action_and_contradiction_status(client, demo):
    snap = client.get(f"/api/sessions/{demo}").json()
    aid, cid = snap["action_items"][0]["id"], snap["contradictions"][0]["id"]
    assert client.patch(f"/api/sessions/{demo}/actions/{aid}", json={"status": "completed"}, headers=H).json()["status"] == "completed"
    assert client.patch(f"/api/sessions/{demo}/actions/{aid}", json={"status": "bogus"}, headers=H).status_code == 422
    assert client.patch(f"/api/sessions/{demo}/contradictions/{cid}", json={"status": "resolved"}, headers=H).status_code == 200


def test_ask_and_global_graph(client, demo):
    r = client.post("/api/ask", json={"question": "When is the mobile launch?"}, headers=H).json()
    assert r["citations"] and r["mode"] == "offline"
    g = client.get("/api/global-graph").json()
    oauth = next(n for n in g["nodes"] if n["label"] == "OAuth2 Migration")
    assert oauth["session_count"] >= 3


def test_frame_upload_validation(client, demo):
    bad = client.post(f"/api/sessions/{demo}/frames", files={"file": ("x.jpg", b"<svg onload=alert(1)>", "image/jpeg")}, headers=H)
    assert bad.status_code == 415
    jpeg = b"\xff\xd8\xff\xe0" + b"0" * 100
    ok = client.post(f"/api/sessions/{demo}/frames", files={"file": ("x.jpg", jpeg, "image/jpeg")}, data={"diff_ratio": "0.3"}, headers=H)
    assert ok.status_code == 200
    img = client.get(f"/api/sessions/{demo}/frames/{ok.json()['id']}")
    assert img.headers["content-type"] == "image/jpeg" and img.content == jpeg


def test_end_summary_and_admin_delete(client, demo):
    end = client.post(f"/api/sessions/{demo}/end", headers=H).json()
    assert end["status"] == "ended" and end["summary"]
    login(client, "reviewer")
    assert client.get("/api/redactions").json()
    audit = client.get("/api/audit").json()
    assert audit["chain_valid"]
    login(client, "admin")
    r = client.delete(f"/api/sessions/{demo}", headers=H).json()
    assert r["deleted"] and r["vectors_removed"] > 0
    assert client.get(f"/api/sessions/{demo}").status_code == 404
