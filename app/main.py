"""BidSage AI web app: chat API, feedback, analytics and pages."""
from __future__ import annotations

import os
import sqlite3
import time
from collections import Counter, OrderedDict
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .engine import ENGINE, GEMINI_KEY, GEMINI_MODEL
from .knowledge import KB

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
DATA = Path(os.environ.get("BIDSAGE_DATA", ROOT / "data"))
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / "bidsage.db"

app = FastAPI(title="BidSage AI")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
SESSIONS: "OrderedDict[str, dict]" = OrderedDict()


@contextmanager
def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


with db() as c:
    c.execute("""create table if not exists messages(id integer primary key, ts real, session text, message text, intent text,
                 domain text, confidence real, engine text, ms real, unanswered integer, feedback integer)""")


def session(sid: str) -> dict:
    sid = (sid or "anon")[:64]
    s = SESSIONS.pop(sid, None) or {}
    SESSIONS[sid] = s
    while len(SESSIONS) > 2000:
        SESSIONS.popitem(last=False)
    return s


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/insights")
def insights_page():
    return FileResponse(STATIC / "insights.html")


@app.get("/healthz")
def health():
    return {"ok": True}


@app.get("/api/info")
def info():
    return {"engine": "gemini+built-in" if GEMINI_KEY else "built-in", "model": GEMINI_MODEL if GEMINI_KEY else None, **ENGINE.stats,
            "domains": Counter(e["domain"] for e in KB),
            "team": [["Shaik Fahad", "3GN24CS131"], ["Shaik Adnan", "3GN24CS130"], ["Shivsharan Reddy", "3GN24CS138"], ["Vinayak Reddy", "3GN24CS178"]]}


@app.post("/api/chat")
def chat(body: dict):
    msg = str(body.get("message", ""))[:500]
    if not msg.strip():
        raise HTTPException(422, "Type a message.")
    r = ENGINE.reply(msg, session(body.get("session_id", "")))
    with db() as c:
        r["id"] = c.execute("insert into messages(ts,session,message,intent,domain,confidence,engine,ms,unanswered) values(?,?,?,?,?,?,?,?,?)",
                            (time.time(), str(body.get("session_id", ""))[:64], msg, r["intent"], r["domain"], r["confidence"], r["engine"], r["ms"],
                             int(bool(r.get("unanswered"))))).lastrowid
    return r


@app.post("/api/feedback")
def feedback(body: dict):
    v = body.get("value")
    if v not in (1, -1):
        raise HTTPException(422, "value must be 1 or -1")
    with db() as c:
        c.execute("update messages set feedback=? where id=?", (v, int(body.get("id", 0))))
    return {"ok": True}


@app.get("/api/kb")
def kb():
    return [{"id": e["id"], "domain": e["domain"], "title": e["title"], "questions": e["questions"][:3], "count": len(e["questions"])} for e in KB]


@app.get("/api/stats")
def stats():
    with db() as c:
        rows = [dict(r) for r in c.execute("select * from messages order by id desc limit 5000")]
    total = len(rows)
    title = {e["id"]: e["title"] for e in KB} | {"gstin_check": "GSTIN check (tool)", "pan_check": "PAN check (tool)", "udyam_check": "Udyam check (tool)", "marks_calc": "Marks calculator (tool)", "cgpa_calc": "CGPA converter (tool)", "fallback": "Not answered"}
    intents = Counter(r["intent"] for r in rows if r["intent"] not in (None, "fallback", "empty"))
    up = sum(1 for r in rows if r["feedback"] == 1)
    down = sum(1 for r in rows if r["feedback"] == -1)
    fmt = lambda t: time.strftime("%d %b, %H:%M", time.gmtime(t + 19800))
    by_hour = Counter(time.strftime("%H", time.gmtime(r["ts"] + 19800)) for r in rows)
    return {
        "total": total, "sessions": len({r["session"] for r in rows}),
        "answered_pct": round(100 * sum(1 for r in rows if not r["unanswered"]) / total) if total else 0,
        "avg_ms": round(sum(r["ms"] or 0 for r in rows) / total, 1) if total else 0,
        "avg_conf": round(sum(r["confidence"] or 0 for r in rows) / total, 2) if total else 0,
        "up": up, "down": down,
        "domains": [{"domain": k, "n": n} for k, n in Counter(r["domain"] or "none" for r in rows).most_common()],
        "intents": [{"intent": k, "title": title.get(k, k.replace("_", " ")), "n": n} for k, n in intents.most_common(10)],
        "unanswered": [{"message": r["message"], "ts": fmt(r["ts"])} for r in rows if r["unanswered"]][:15],
        "recent": [{"message": r["message"], "intent": title.get(r["intent"], r["intent"]), "domain": r["domain"], "engine": r["engine"], "confidence": r["confidence"] or 0, "ms": round(r["ms"] or 0, 1), "ts": fmt(r["ts"])} for r in rows[:12]],
        "hours": [by_hour.get(f"{h:02d}", 0) for h in range(24)],
        "engine": "gemini+built-in" if GEMINI_KEY else "built-in",
    }
