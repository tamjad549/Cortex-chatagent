from src import rag


def test_health_and_admin_routes(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    r_root = client.get("/")
    assert r_root.status_code == 200
    assert r_root.json()["admin_url"] == "/admin"

    r_admin = client.get("/admin")
    assert r_admin.status_code == 200
    assert "Cortex ChatAgent Admin" in r_admin.text


def test_cors_allows_vercel_netlify_and_deploy_previews(client):
    headers = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    allowed_origins = [
        "https://cortex-chatagent.vercel.app",
        "https://cortex-chatagent.netlify.app",
        "https://deploy-preview-123--cortex-chatagent.netlify.app",
    ]

    for origin in allowed_origins:
        response = client.options("/chat", headers={**headers, "Origin": origin})
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin

    denied = client.options(
        "/chat",
        headers={**headers, "Origin": "https://unrelated-site.example"},
    )
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers


def test_chat_answered_and_empty_validation(client, monkeypatch):
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda q: {"answer": "ML Foundations costs Rs 25,000.", "found": True, "sources": ["courses.md"]},
    )

    bad = client.post("/chat", json={"message": "   ", "session_id": "web-1", "channel": "web"})
    assert bad.status_code == 400

    res = client.post("/chat", json={"message": "ML fee?", "session_id": "web-1", "channel": "web"})
    assert res.status_code == 200
    data = res.json()
    assert data["found"] is True
    assert data["status"] == "bot"
    assert data["sources"] == ["courses.md"]
    assert "25,000" in data["answer"]


def test_handoff_on_keyword_reply_and_resolve(client):
    res = client.post(
        "/chat",
        json={"message": "Mujhe insaan se baat karni hai", "session_id": "web-kw", "channel": "web"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "handoff"

    # Follow-up while waiting for human stays in handoff
    res2 = client.post("/chat", json={"message": "Hello?", "session_id": "web-kw", "channel": "web"})
    assert res2.json()["status"] == "handoff"

    handoffs = client.get("/handoffs").json()
    assert len(handoffs) == 1
    assert handoffs[0]["session_id"] == "web-kw"
    assert handoffs[0]["handoff_reason"] == "customer_request"

    reply = client.post("/handoffs/web-kw/reply", json={"text": "Hi! Taha here, how can I help?"})
    assert reply.status_code == 200

    msgs = client.get("/sessions/web-kw/messages").json()
    assert any(m["role"] == "agent" and "Taha here" in m["text"] for m in msgs["messages"])

    resolved = client.post("/handoffs/web-kw/resolve")
    assert resolved.status_code == 200
    assert client.get("/handoffs").json() == []


def test_handoff_after_two_unanswered_and_analytics(client, monkeypatch):
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda q: {"answer": rag.FALLBACK_REPLY, "found": False, "sources": []},
    )

    r1 = client.post("/chat", json={"message": "Unknown q1", "session_id": "web-miss", "channel": "web"})
    assert r1.json()["status"] == "bot"
    assert r1.json()["found"] is False

    r2 = client.post("/chat", json={"message": "Unknown q2", "session_id": "web-miss", "channel": "web"})
    assert r2.json()["status"] == "handoff"

    analytics = client.get("/analytics").json()
    assert analytics["total_sessions"] == 1
    assert analytics["unanswered"] == 2
    assert analytics["handoffs_waiting"] == 1
    assert analytics["top_unanswered"][0]["times"] == 1
