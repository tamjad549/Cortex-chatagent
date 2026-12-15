from types import SimpleNamespace

from src import ingest, rag

ADMIN_AUTH = ("test-admin", "test-admin-password")


class _FakeCollection:
    def __init__(self):
        self.items = []

    def count(self):
        return len(self.items)

    def get(self, where=None, include=None):
        if where and "source" in where:
            matched = [it for it in self.items if it["metadata"].get("source") == where["source"]]
        else:
            matched = self.items
        return {
            "ids": [it["id"] for it in matched],
            "metadatas": [it["metadata"] for it in matched],
        }


class _FakeStore:
    def __init__(self):
        self._collection = _FakeCollection()
        self._seq = 0

    def add_documents(self, docs):
        for d in docs:
            self._seq += 1
            self._collection.items.append({
                "id": f"doc-{self._seq}",
                "content": d.page_content,
                "metadata": dict(d.metadata),
            })

    def delete(self, ids):
        id_set = set(ids)
        self._collection.items = [it for it in self._collection.items if it["id"] not in id_set]

    def reset_collection(self):
        self._collection.items.clear()


def test_whatsapp_verification_and_webhooks(client, monkeypatch):
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda q: {"answer": "Classes are in Gulberg III, Lahore.", "found": True, "sources": ["about.md"]},
    )

    bad = client.get("/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "123"})
    assert bad.status_code == 403

    ok = client.get(
        "/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "cortex-whatsapp-verify", "hub.challenge": "98765"},
    )
    assert ok.status_code == 200
    assert ok.text == "98765"

    meta_payload = {
        "entry": [{
            "changes": [{
                "value": {
                    "messages": [{
                        "id": "wamid.1",
                        "from": "923001234567",
                        "type": "text",
                        "text": {"body": "Where is your campus?"},
                    }]
                }
            }]
        }]
    }
    r_meta = client.post("/whatsapp/webhook", json=meta_payload)
    assert r_meta.status_code == 200
    body = r_meta.json()
    assert body["processed"] == 1
    assert body["replies"][0]["session_id"] == "wa-923001234567"
    assert "Gulberg III" in body["replies"][0]["answer"]

    r_twilio = client.post(
        "/whatsapp/webhook",
        data={"From": "whatsapp:+923009998877", "Body": "Campus location?", "MessageSid": "SM123"},
    )
    assert r_twilio.status_code == 200
    assert "application/xml" in r_twilio.headers["content-type"]
    assert "<Response><Message>Classes are in Gulberg III, Lahore.</Message></Response>" in r_twilio.text

    r_sim = client.post(
        "/whatsapp/simulate",
        json={"from_number": "+923005556666", "message": "Hello"},
        auth=ADMIN_AUTH,
    )
    assert r_sim.status_code == 200
    assert r_sim.json()["session_id"] == "wa-923005556666"

    sessions = client.get("/sessions", params={"channel": "whatsapp"}, auth=ADMIN_AUTH).json()
    assert len(sessions) == 3


def test_knowledge_base_upload_list_delete_and_reingest(client, monkeypatch):
    fake_store = _FakeStore()
    monkeypatch.setattr(ingest, "get_vectorstore", lambda: fake_store)

    r_bad = client.post(
        "/kb/docs/upload",
        files={"file": ("malware.exe", b"binary", "application/octet-stream")},
        auth=ADMIN_AUTH,
    )
    assert r_bad.status_code == 400

    r_up = client.post(
        "/kb/docs/upload",
        files={"file": ("faq.md", b"## Timings\nOpen 10 AM to 6 PM Monday to Saturday.", "text/markdown")},
        auth=ADMIN_AUTH,
    )
    assert r_up.status_code == 200
    assert r_up.json()["doc"]["name"] == "faq.md"
    assert r_up.json()["doc"]["chunks"] >= 1

    r_list = client.get("/kb/docs", auth=ADMIN_AUTH)
    assert r_list.status_code == 200
    assert r_list.json()["total_docs"] == 1
    assert r_list.json()["docs"][0]["chunks"] >= 1

    r_re = client.post("/kb/reingest", auth=ADMIN_AUTH)
    assert r_re.status_code == 200
    assert r_re.json()["total_chunks"] >= 1

    r_del = client.delete("/kb/docs/faq.md", auth=ADMIN_AUTH)
    assert r_del.status_code == 200
    assert client.get("/kb/docs", auth=ADMIN_AUTH).json()["total_docs"] == 0


def test_rag_answer_and_no_answer_fallback(monkeypatch):
    fake_docs = [SimpleNamespace(page_content="Fee is Rs 2,000.", metadata={"source": "admissions-fees.md"})]
    monkeypatch.setattr(rag, "retrieve", lambda q, k=3: fake_docs)

    class _FakeLLM:
        def __init__(self, reply):
            self._reply = reply

        def __ror__(self, other):
            return self

        def invoke(self, _inputs):
            return SimpleNamespace(content=self._reply)

        def __call__(self, _inputs):
            return SimpleNamespace(content=self._reply)

    monkeypatch.setattr(rag, "get_llm", lambda: _FakeLLM("Registration fee is Rs 2,000."))
    ok = rag.answer_question("What is registration fee?")
    assert ok["found"] is True
    assert ok["sources"] == ["admissions-fees.md"]

    monkeypatch.setattr(rag, "get_llm", lambda: _FakeLLM("NO_ANSWER"))
    miss = rag.answer_question("Do you sell pizza?")
    assert miss["found"] is False
    assert miss["sources"] == []
    assert miss["answer"] == rag.FALLBACK_REPLY
