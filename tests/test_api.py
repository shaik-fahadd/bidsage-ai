import os, tempfile
os.environ["BIDSAGE_DATA"] = tempfile.mkdtemp()
os.environ.pop("GEMINI_API_KEY", None)
from fastapi.testclient import TestClient
from app.main import app
c = TestClient(app)

def test_pages():
    assert c.get("/").status_code == 200 and "BidSage AI" in c.get("/").text
    assert c.get("/insights").status_code == 200
    assert c.get("/healthz").status_code == 200

def test_info():
    i = c.get("/api/info").json()
    assert i["engine"] == "built-in" and i["entries"] >= 60

def test_chat_feedback_stats():
    r = c.post("/api/chat", json={"message": "hi", "session_id": "t"}).json()
    assert r["intent"] == "s_greet" and r["id"]
    assert c.post("/api/feedback", json={"id": r["id"], "value": 1}).json()["ok"]
    s = c.get("/api/stats").json()
    assert s["total"] >= 1 and s["up"] >= 1

def test_empty_message_rejected():
    assert c.post("/api/chat", json={"message": "  "}).status_code == 422

def test_kb():
    assert len(c.get("/api/kb").json()) >= 60
