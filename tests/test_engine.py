import pytest
from app.engine import Engine, normalise

E = Engine()
def ask(q, state=None):
    return E.reply(q, state if state is not None else {"history": []})

@pytest.mark.parametrize("q,intent", [
    ("hi", "s_greet"), ("hello there", "s_greet"), ("good morning", "s_greet"),
    ("how are you", "s_howareyou"), ("thanks", "s_thanks"), ("bye", "s_bye"),
    ("tell me a joke", "s_joke"), ("who made you", "s_creator"),
    ("which branches are offered", "g_branches"), ("ai ml branch", "g_branches"),
    ("is there a hostel", "g_hostel"), ("where is gndec located", "g_location"),
    ("gndec kaha hai", "g_location"), ("how many marks to pass", "v_pass"),
    ("what is the attendance rule", "v_attendance"), ("what is usn", "v_usn"),
    ("what is bidsure", "b_what"), ("emd kya hai", "b_emd"), ("what is gstin", "b_gstin"),
    ("how does bidsure detect edited documents", "b_forensics"),
    ("what is tf-idf", "a_tfidf"), ("what is rag", "a_rag"),
])
def test_intents(q, intent):
    assert ask(q)["intent"] == intent

@pytest.mark.parametrize("q", ["who is the prime minister of india", "what is python", "what is the capital of france"])
def test_off_topic_falls_back(q):
    r = ask(q)
    assert r["intent"] == "fallback" and r["unanswered"]

def test_gstin_tool():
    assert "valid" in ask("check gstin 29AARFB2209Q1ZU")["reply"]
    assert "problem" in ask("check gstin 29AARFB2209Q1ZX")["reply"]

def test_marks_calculator():
    r = ask("I got 22 in internals, how much do I need?")
    assert r["intent"] == "marks_calc" and "36/100" in r["reply"]

def test_cgpa():
    assert "74.5%" in ask("convert cgpa 8.2 to percentage")["reply"]

def test_followup_context():
    st = {"history": []}
    ask("what is emd", st)
    assert ask("tell me more", st)["domain"] == "bidsure"

def test_normalise_hinglish_and_shortforms():
    assert normalise("wat is clg fees??") .startswith("what is college fees")

def test_trace_present():
    r = ask("what is bidsure")
    assert [s["step"] for s in r["trace"]][0] == "Normalise" and r["matches"]
