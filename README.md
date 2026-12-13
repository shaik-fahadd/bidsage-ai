# BidSage AI

An AI chatbot for **Guru Nanak Dev Engineering College (GNDEC), Bidar** and the **BidSure** tender-compliance project.
Built for the PBL activity *Developing Chatbots using AI Tools*, Department of CSE.

**Live:** https://bidsage-ai.onrender.com · **Insights:** https://bidsage-ai.onrender.com/insights

## Features
- Answers questions about GNDEC (branches, admission, fees, hostel, library, placements, contact)
- VTU rules: passing marks, attendance, CGPA to percentage, results, USN
- BidSure and tender terms: GSTIN, PAN, Udyam, EMD, document forensics, collusion
- Small talk: greetings, jokes, motivation, time and date
- Understands short forms and Hinglish ("clg fees", "emd kya hai")
- Live tools: GSTIN check-digit validator, VTU marks calculator, CGPA converter
- "How I answered" panel showing each step and match score
- Voice input and spoken replies, feedback buttons, insights dashboard
- Optional Google Gemini answers grounded on the knowledge base (RAG)

## How it works
Text is normalised, built-in tools are tried, then a TF-IDF model (word + character n-grams) ranks
516 example questions across 61 topics by cosine similarity. Confidence thresholds decide whether to
answer, suggest, or fall back; Gemini is used only when `GEMINI_API_KEY` is set.

## Tech stack
Python 3.11 · FastAPI · scikit-learn · SQLite · HTML/CSS/JavaScript · Docker · Render

## Run locally
```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
# open http://localhost:8000
python -m pytest -q   # 36 tests
```

## Team Fahad (Dept. of CSE, GNDEC Bidar)
| Name | USN | Role |
| --- | --- | --- |
| Shaik Fahad | 3GN24CS131 | Team Lead |
| Shaik Adnan | 3GN24CS130 | Member |
| Shivsharan Reddy | 3GN24CS138 | Member |
| Vinayak Reddy | 3GN24CS178 | Member |
