# Quote Parser

Supplier replies are messy: a one-line email ("can only do a bigger MOQ. Regards, S."), a RE: RE: RE: thread where the latest offer overrides the old one, a PDF quotation, an Excel stock sheet. Someone has to read each one and type it into a comparison.

Quote Parser takes those replies and gives you, per part:

- **one clean, comparable quote per supplier**: price breaks, MOQ, lead time, validity, conditions
- **the real cost for the quantity you need**: per-piece price at the tier you'd actually hit, MOQ forced up where needed, pack prices ("Rs 380 per reel of 5000") turned into per-piece, all converted to INR
- **the catches, flagged**: MOQ above what you need, too slow for your deadline, expiring today, tax extra, no warranty, no price at all
- **a recommendation**: who to go with, how much more the next best costs, and what to watch out for
- **a drafted reply to every supplier**: confirm and ask for a PI from the winner, ask the others to match, drop the MOQ, speed up, or share a price

## How it works

```
reply (email / thread / PDF / XLSX)
   └─ extract.py   file → text (pdfplumber; a stdlib .xlsx reader)
       └─ parse.py   ONE LLM call: Gemini with a fixed JSON schema, temperature 0
           └─ compare.py   plain Python: per-piece price, FX, flags, ranking, follow-up drafts
```

The LLM only does what needs language understanding: reading the reply, picking the latest offer in a thread, and resolving "valid till friday" against the quote date. Everything that has to be exactly right (tier selection, pack-size maths, currency conversion, flags, ranking) is deterministic code with unit tests. If Gemini's main model is overloaded, it falls back to Flash-Lite. Parses are cached by a hash of the input text.

## Accuracy

`samples/` has 10 made-up supplier replies covering the usual mess: casual emails, a revised RE: thread, a forwarded thread with a superseded price, two PDF quotations, an Excel stock sheet with two parts, INR and USD, per-reel pricing, and a reply with no price at all. `samples/answers.json` has hand-labelled correct answers.

```
python -m evals.run_eval
```

Latest run: **64/66 fields correct (97%)** across 11 (reply, part) pairs: part found, currency, lead time, validity date and per-piece price are all 11/11. Both misses are an MOQ that is only *implied* (a "1–99" tier, or price per reel with no stated minimum). See [evals/RESULTS.md](evals/RESULTS.md).

## Run it

```
pip install -r requirements.txt
set GOOGLE_API_KEY=...        # PowerShell: $env:GOOGLE_API_KEY="..."
uvicorn app.main:app --port 8765
```

Open http://localhost:8765, click **Load 10 sample replies**, then **Parse & compare**. The samples are cached, so the demo works without an API key.

Tests (no API calls): `pytest -q`

## Next steps

- Read replies straight from a shared inbox and attach them to the open RFQ automatically
- Use the RFQ to resolve implied MOQs (tier floors, reel sizes)
- Live FX rates and landed cost (duty by HS code, freight, GST)
- Learn which suppliers usually match a counter-offer, and suggest the follow-up order

Built by Anagha Katla. Sample suppliers, people and prices are fictional.
