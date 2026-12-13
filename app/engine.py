"""BidSage AI's answer engine.

Pipeline for one message:
  1. normalise the text (lower case, short forms, spelling slips)
  2. tools: GSTIN / PAN / Udyam checker, VTU marks-needed calculator, CGPA → %, date / time
  3. retrieval: TF-IDF (word 1-2 grams + character 2-5 grams) over every example question,
     cosine similarity, best entry per knowledge item, with a small boost for the topic
     the conversation is already on
  4. decide: confident → answer; unsure → answer and suggestions; no match → fallback,
     or Gemini grounded on the top matches (RAG) when GEMINI_API_KEY is set
Every reply carries a trace of these steps for the "How I answered" panel."""
from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion

from . import ids
from .knowledge import JOKES, KB, SYNONYMS

IST = timezone(timedelta(hours=5, minutes=30))
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
HIGH, LOW = 0.42, 0.26
DOMAIN_WORDS = {
    "gndec": r"\b(gndec|college|campus|vtu|hostel|admission|fees|branch|department|principal|library|placement|exam|marks|attendance|cgpa|sgpa|usn|bidar)\b",
    "bidsure": r"\b(bidsure|tender|bid|bids|gstin|pan|udyam|emd|msme|vendor|officer|forensic|collusion|contractor|procurement)\b",
    "ai": r"\b(chatbot|nlp|tf-?idf|cosine|rag|llm|gemini|algorithm|intent|machine learning)\b",
}
FOLLOW = re.compile(r"^(tell me more|more|more details|details|explain more|elaborate|go on|continue|and then|why|how so|what else|anything else\??)$")
DOMAIN_NAME = {"gndec": "GNDEC & VTU", "bidsure": "BidSure & tenders", "ai": "AI concepts", "smalltalk": "Small talk", "tool": "Tool"}


def normalise(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"[“”\"'`]", "", t)
    t = re.sub(r"[?!.]+$", "", t)
    for k, v in SYNONYMS.items():
        if " " in k:
            t = re.sub(rf"\b{re.escape(k)}\b", v, t)
    words = re.findall(r"[a-z0-9\-\.₹%]+|[^\sa-z0-9]", t)
    out = [SYNONYMS.get(w, w) for w in words]
    t = " ".join(w for w in out if w)
    t = re.sub(r"(.)\1{2,}", r"\1\1", t)  # "hiiii" -> "hii"
    return re.sub(r"\s+", " ", t).strip()


STOP = set("a an the is are was were be to of in on for and or at by with from what which who whom whose how when where why do does did can could "
           "you your i me my we our it its this that there their they he she tell about please give show any some much many is am will would "
           "should shall have has had get got know want need".split())


def content(text: str) -> set:
    return {w[:4] for w in re.findall(r"[a-z0-9]+", text) if len(w) >= 3 and w not in STOP}


class Engine:
    _last_text = ""

    def __init__(self):
        self.entries = {e["id"]: e for e in KB}
        self.rows, self.owner = [], []
        for e in KB:
            for q in e["questions"] + [e["title"]]:
                self.rows.append(normalise(q))
                self.owner.append(e["id"])
        self.vocab: dict[str, set] = {}
        for r, eid in zip(self.rows, self.owner):
            self.vocab.setdefault(eid, set()).update(content(r))
        self.vec = FeatureUnion([
            ("w", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b\w+\b")),
            ("c", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
        ])
        m = self.vec.fit_transform(self.rows)
        self.M = m.multiply(1 / np.sqrt(m.multiply(m).sum(axis=1))).tocsr()
        self.stats = {"entries": len(KB), "examples": len(self.rows), "features": self.M.shape[1]}

    # ------------------------------------------------------------------ retrieval
    def rank(self, text: str, prev_domain: str | None = None, k: int = 5):
        q = self.vec.transform([text])
        n = np.sqrt(q.multiply(q).sum())
        if n == 0:
            return []
        sims = (self.M @ (q / n).T).toarray().ravel()
        best: dict[str, float] = {}
        for i, s in enumerate(sims):
            eid = self.owner[i]
            if s > best.get(eid, 0):
                best[eid] = float(s)
        hinted = {d for d, rx in DOMAIN_WORDS.items() if re.search(rx, text)}
        qwords = content(text)
        for eid in best:
            if qwords and not (qwords & self.vocab[eid]):
                best[eid] = min(best[eid] * 0.55, LOW - 0.01)  # shares letters but no real topic word: off-topic
        for eid, s in best.items():
            d = self.entries[eid]["domain"]
            if d in hinted:
                best[eid] = s * 1.12
            elif prev_domain and d == prev_domain and len(text.split()) <= 5:
                best[eid] = s * 1.06
            if d == "smalltalk" and len(text.split()) > 5:
                best[eid] *= 0.85  # long messages are rarely small talk
        return sorted(best.items(), key=lambda kv: -kv[1])[:k]

    # ------------------------------------------------------------------ tools
    def tools(self, raw: str, text: str):
        up = raw.upper()
        m = ids.GSTIN_RE.search(up) or re.search(r"\b(\d{2}[A-Z0-9]{13})\b", up) if re.search(r"gst", text) or ids.GSTIN_RE.search(up) else None
        if m:
            g = ids.check_gstin(m.group(1))
            ex = ids.explain_gstin(m.group(1))
            lines = [f"**GSTIN {g['value']}**: " + ("✅ **valid**" if g["valid"] else "❌ **has a problem**")]
            if g.get("state"):
                lines.append(f"- State code **{g['value'][:2]}** → {g['state']}")
            if g.get("pan"):
                lines.append(f"- PAN inside: **{g['pan']}**")
            if ex:
                lines.append(f"- Check character: expected **{ex['expected']}**, found **{ex['given']}** (weighted sum {ex['total']}, mod 36 = {ex['mod']})")
            lines += [f"- ⚠️ {p}" for p in g["problems"]]
            return "gstin_check", "\n".join(lines), ["What is GSTIN?", "Check PAN AAKCS4821M"], {"tool": "GSTIN validator", "result": g["valid"]}
        m = ids.UDYAM_RE.search(up)
        if m:
            u = ids.check_udyam(m.group(1))
            txt = f"**{u['value']}**: " + ("✅ valid Udyam format" if u["valid"] else "❌ " + "; ".join(u["problems"])) + (f"\n- State: {u['state']}" if u.get("state") else "")
            return "udyam_check", txt, ["What is Udyam?", "What is EMD?"], {"tool": "Udyam validator", "result": u["valid"]}
        m = ids.PAN_RE.search(up)
        if m and re.search(r"\bpan\b|check|valid", text):
            p = ids.check_pan(m.group(1))
            txt = f"**PAN {p['value']}**: " + ("✅ valid format" if p["valid"] else "❌ " + "; ".join(p["problems"])) + (f"\n- Holder type (4th letter): **{p['holder_type']}**" if p.get("holder_type") else "")
            return "pan_check", txt, ["What is PAN format?", "What is GSTIN?"], {"tool": "PAN validator", "result": p["valid"]}
        m = re.search(r"(?:got|scored|have|internals?|cie)\D{0,25}?(\d{1,2}(?:\.\d)?)\b", text)
        if m and re.search(r"internals?|cie|need|pass|external|see", text):
            cie = float(m.group(1))
            if cie > 50:
                return "marks_calc", "Internal (CIE) marks are out of **50** under the VTU 2022 scheme. Tell me a number from 0 to 50.", ["VTU passing marks"], {"tool": "Marks calculator"}
            if cie < 20:
                txt = (f"With **{cie:g}/50** in CIE you're **below the 40% (20/50) CIE minimum**, so you may not be eligible to write the SEE for that course. "
                       "Talk to your course teacher about improvement tests or assignments.")
            else:
                need_scaled = max(17.5, 40 - cie)          # SEE counted out of 50
                need_paper = max(35, 2 * (40 - cie))        # SEE paper out of 100
                txt = (f"With **{cie:g}/50** in CIE:\n- You need at least **{need_paper:g}/100** in the SEE paper (scaled to {need_scaled:g}/50)\n"
                       f"- That satisfies **SEE ≥ 35%** and **CIE + SEE ≥ 40/100**.\n\n"
                       f"For a **first class (60%+)** you'd need about **{max(35, 2 * (60 - cie)):g}/100** in the SEE.")
            return "marks_calc", txt, ["VTU passing marks", "Convert CGPA 8.2 to percentage"], {"tool": "VTU marks calculator", "cie": cie}
        m = re.search(r"(?:convert|cgpa|sgpa|percentage)\D{0,20}?(\d{1,2}(?:\.\d{1,2})?)", text)
        if m and re.search(r"convert|cgpa|sgpa|percent", text):
            c = float(m.group(1))
            if 0 < c <= 10:
                p = round((c - 0.75) * 10, 2)
                return "cgpa_calc", f"**CGPA {c:g} → {p:g}%**\n\nVTU formula: (CGPA − 0.75) × 10 = ({c:g} − 0.75) × 10 = **{p:g}%**", ["What is CGPA?", "VTU passing marks"], {"tool": "CGPA converter", "cgpa": c}
        return None

    # ------------------------------------------------------------------ fill templates
    def fill(self, text: str) -> str:
        now = datetime.now(IST)
        h = now.hour
        greet = ("Hello" if h < 5 else "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening" if h < 22 else "Hello")
        said = re.search(r"good (morning|afternoon|evening|night)|namaste|namaskara|sat sri akal|assalamualaikum", self._last_text)
        if said:
            greet = said.group(0).title() if said.group(0).startswith("good") else said.group(0).title()
        return (text.replace("{greeting}", greet).replace("{joke}", random.choice(JOKES))
                .replace("{time}", f"It's **{now.strftime('%I:%M %p').lstrip('0')}** in India (IST).")
                .replace("{date}", f"Today is **{now.strftime('%A, %d %B %Y')}**."))

    # ------------------------------------------------------------------ Gemini (RAG)
    def gemini(self, message: str, context: list, history: list) -> str | None:
        if not GEMINI_KEY:
            return None
        facts = "\n\n".join(f"[{e['title']}]\n{e['answer']}\n{e.get('more') or ''}" for e in context)
        hist = "\n".join(f"{h['role']}: {h['text']}" for h in history[-6:])
        prompt = ("You are BidSage AI, a friendly assistant for Guru Nanak Dev Engineering College (GNDEC), Bidar and the BidSure tender-compliance project. "
                  "Answer in under 120 words, using light markdown. Use ONLY the facts below for anything about GNDEC, VTU rules or BidSure; "
                  "if the facts don't cover it, say you don't have that information and suggest contacting the college office (08482-226949). "
                  "General small talk and general knowledge are fine.\n\nFACTS:\n" + facts + "\n\nCONVERSATION:\n" + hist + f"\nuser: {message}\nassistant:")
        body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.4, "maxOutputTokens": 400}}).encode()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_KEY}"
        try:
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=12) as r:
                d = json.loads(r.read())
            return d["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            return None

    # ------------------------------------------------------------------ main
    def reply(self, message: str, state: dict) -> dict:
        t0 = time.perf_counter()
        raw = (message or "").strip()[:500]
        text = normalise(raw)
        self._last_text = text
        trace = [{"step": "Normalise", "detail": f"“{raw}” → “{text}”"}]
        state.setdefault("history", []).append({"role": "user", "text": raw})
        prev = state.get("last")
        out = {"reply": "", "intent": None, "domain": None, "confidence": 0.0, "suggestions": [], "source": None, "engine": "built-in", "matches": []}
        if not text:
            out.update(reply="Type a question, or try one of the suggestions below.", intent="empty", suggestions=["What can you do?"])
            return self._done(out, trace, t0, state)

        tool = self.tools(raw, text)
        if tool:
            intent, ans, sug, info = tool
            trace.append({"step": "Tool", "detail": f"{info['tool']} matched the message"})
            out.update(reply=ans, intent=intent, domain="tool", confidence=1.0, suggestions=sug, source="Built-in calculator / validator")
            state["last"] = None
            return self._done(out, trace, t0, state)
        trace.append({"step": "Tools", "detail": "No GSTIN, PAN, Udyam, marks or CGPA pattern found"})

        if prev and FOLLOW.match(text):
            e = self.entries[prev]
            trace.append({"step": "Context", "detail": f"Follow-up to “{e['title']}”"})
            out.update(reply=e.get("more") or e["answer"], intent=e["id"], domain=e["domain"], confidence=1.0,
                       suggestions=e["followups"], source=e["source"])
            return self._done(out, trace, t0, state)
        if text in ("another joke", "one more", "another one") and prev == "s_joke":
            out.update(reply=self.fill("{joke}"), intent="s_joke", domain="smalltalk", confidence=1.0, suggestions=["Tell me another joke"])
            return self._done(out, trace, t0, state)

        prev_domain = self.entries[prev]["domain"] if prev else None
        ranked = self.rank(text, prev_domain)
        out["matches"] = [{"id": i, "title": self.entries[i]["title"], "domain": self.entries[i]["domain"], "score": round(s, 3)} for i, s in ranked]
        trace.append({"step": "Retrieve", "detail": "TF-IDF + cosine over " + str(self.stats["examples"]) + " example questions; top: " +
                      ", ".join(f"{self.entries[i]['title']} {s:.2f}" for i, s in ranked[:3])})
        best_id, best = ranked[0] if ranked else (None, 0.0)
        if best >= LOW:
            e = self.entries[best_id]
            out.update(reply=self.fill(e["answer"]), intent=e["id"], domain=e["domain"], confidence=round(min(best, 1.0), 3),
                       suggestions=list(e["followups"]), source=e["source"])
            if best < HIGH and e["domain"] != "smalltalk":
                alts = [self.entries[i]["title"] for i, s in ranked[1:4] if s >= LOW * 0.8 and self.entries[i]["domain"] != "smalltalk"]
                if alts:
                    out["suggestions"] = (alts + out["suggestions"])[:4]
                    out["reply"] += "\n\n_Not what you meant? Try one of the suggestions below._"
                trace.append({"step": "Decide", "detail": f"Medium confidence ({best:.2f}): answer plus alternatives"})
            else:
                trace.append({"step": "Decide", "detail": f"Confident ({best:.2f} ≥ {HIGH if e['domain'] != 'smalltalk' else LOW}): answer from “{e['title']}”"})
            state["last"] = e["id"]
            if GEMINI_KEY and best < HIGH and e["domain"] != "smalltalk":
                g = self.gemini(raw, [self.entries[i] for i, _ in ranked[:3]], state.get("history", []))
                if g:
                    out.update(reply=g, engine="gemini")
                    trace.append({"step": "Generate", "detail": f"Gemini ({GEMINI_MODEL}) wrote the answer from the top 3 retrieved facts (RAG)"})
            return self._done(out, trace, t0, state)

        g = self.gemini(raw, [self.entries[i] for i, _ in ranked[:3]], state.get("history", [])) if GEMINI_KEY else None
        if g:
            trace.append({"step": "Generate", "detail": f"No confident match; Gemini ({GEMINI_MODEL}) answered with retrieved facts as context"})
            out.update(reply=g, intent="gemini", domain="ai", confidence=round(best, 3), engine="gemini",
                       suggestions=[self.entries[i]["title"] for i, _ in ranked[:3]])
        else:
            trace.append({"step": "Decide", "detail": f"No confident match (best {best:.2f} < {LOW}); fallback with suggestions"})
            out.update(reply="Hmm, even a sage doesn't know everything yet. 🤔 I know about **GNDEC**, **VTU rules**, **BidSure and tenders**, and **AI basics**. "
                             "Try rephrasing, or pick a suggestion below.", intent="fallback", domain=None, confidence=round(best, 3),
                       suggestions=[self.entries[i]["title"] for i, _ in ranked[:3]] or ["What can you do?"])
            out["unanswered"] = True
        state["last"] = None
        return self._done(out, trace, t0, state)

    def _done(self, out, trace, t0, state):
        out["trace"] = trace
        out["ms"] = round((time.perf_counter() - t0) * 1000, 1)
        out["domain_label"] = DOMAIN_NAME.get(out["domain"], "")
        h = state.setdefault("history", [])
        h.append({"role": "assistant", "text": re.sub(r"[*_#>`]", "", out["reply"])[:400]})
        del h[:-12]
        return out


ENGINE = Engine()
