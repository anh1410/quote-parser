# Quote Parser

A tool I built that turns messy supplier replies into one clean, comparable quote per supplier, and tells you who to go with.

**Live:** https://quote-parser-bpam.onrender.com

## Why I built it

Supplier replies come in every shape: a one-line email, a RE: RE: RE: thread where the latest offer replaces the old one, a PDF quotation, an Excel stock sheet. Someone has to read each one and type it into a comparison by hand. I wanted to see how much of that could be done reliably, with an LLM only where it is really needed.

## What it does

- Reads emails, threads, PDFs and XLSX files and pulls out price breaks, MOQ, lead time, validity and conditions.
- Works out the real per-piece cost for the quantity you need: the right price tier, MOQ raised where needed, pack prices ("Rs 380 per reel of 5000") turned into per-piece, all in INR.
- Flags the catches: MOQ above what you need, too slow for your deadline, expiring today, tax extra, no warranty, no price at all.
- Recommends a supplier and shows how much more the next best one costs.
- Drafts a reply to every supplier: ask the winner for a PI, and ask the others to match, lower the MOQ, deliver faster or share a price.

## How it works

```
reply (email / thread / PDF / XLSX)
   └─ extract.py   file → text (pdfplumber; a stdlib .xlsx reader)
       └─ parse.py   ONE LLM call: Gemini with a fixed JSON schema, temperature 0
           └─ compare.py   plain Python: per-piece price, FX, flags, ranking, follow-up drafts
```

Gemini only does the parts that need language understanding: reading the reply, picking the latest offer in a thread, and working out dates like "valid till friday". Everything that has to be exactly right (tier choice, pack maths, currency conversion, flags, ranking) is plain Python with unit tests. If the main Gemini model is overloaded, it falls back to Flash-Lite. Parses are cached by a hash of the input text.

## Accuracy

`samples/` has 10 made-up supplier replies covering the usual mess, and `samples/answers.json` has the correct answers, labelled by hand. Run `python -m evals.run_eval` to check.

Latest run: 64/66 fields correct (97%) across 11 (reply, part) pairs. Both misses are an MOQ that is only implied, not stated. Details are in [evals/RESULTS.md](evals/RESULTS.md).

## Tech

Python, FastAPI, Gemini (google-genai), pdfplumber, pytest, plain HTML/JS front end, deployed on Render.

## Run it locally

```
pip install -r requirements.txt
set GOOGLE_API_KEY=...        # PowerShell: $env:GOOGLE_API_KEY="..."
uvicorn app.main:app --port 8765
```

Open http://localhost:8765, click **Load 10 sample replies**, then **Parse & compare**. The samples are cached, so the demo works without an API key.

Tests (no API calls): `pytest -q`

## What I'd improve next

- Read replies straight from a shared inbox and attach them to the open RFQ.
- Use the RFQ to fill in implied MOQs (tier floors, reel sizes), which caused both eval misses.
- Use live exchange rates and add landed cost (duty, freight, GST).

Sample suppliers, people and prices are fictional.
