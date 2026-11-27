"""The one LLM step: supplier reply text -> ExtractedQuote.

Gemini is called with a fixed JSON schema and temperature 0, so the output is
always the same shape. Results are cached on disk by a hash of the input, so
re-running the demo or the eval does not spend extra API calls.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from .schema import ExtractedQuote

PROMPT_VERSION = "v3"
CACHE_DIR = Path(os.getenv("QP_CACHE_DIR", Path(__file__).resolve().parent.parent / ".cache"))

INSTRUCTIONS = """You extract supplier quotes for electronic components from raw supplier replies
(emails, email threads, PDF quotations converted to text, or spreadsheet rows).

Rules:
- Return only what the supplier actually offered. Never invent prices, quantities or dates.
- If the message is a thread with several offers, use ONLY the most recent offer from the supplier,
  and set superseded_offer_ignored to true. Quoted lines starting with '>' and forwarded older
  messages are history, not the current offer.
- One line per distinct part offered. Copy part numbers exactly as written.
- Price breaks: one entry per quantity tier. If a price is per reel/tray/pack, set per_qty to the pieces
  in that pack (for example 'Rs 380 per reel of 5000' -> price 380, per_qty 5000).
- If a minimum is stated ('MOQ 250', 'min 1 reel', '1000 pcs min', lowest tier '200+'), set moq in pieces.
  If nothing about a minimum is stated, leave moq null.
- Lead time in calendar days: 'stock'/'same day' = 0, '1 wk' = 7, '2-3 weeks' = 14 to 21,
  '3 working days' = 3, '4-5 weeks' = 28 to 35. If the supplier says stock ships in N days, use N.
- validity_date: resolve against the date of the latest offer. 'valid 7 days' from 23 Nov = 30 Nov.
  'this month' = last day of that month. 'confirm by friday' = the coming Friday after the quote date.
  '15 days from the date of this quotation' = quote date + 15 days. If no validity is given, null.
- currency: ISO code. 'Rs', '₹', 'INR' -> INR. '$' with an overseas supplier -> USD. null if no price.
- conditions: short phrases for anything that changes real cost or risk (advance payment, GST/tax
  extra or excluded, EXW/DDP incoterms, no warranty, full tray only, price may change, etc.).
"""


def _cache_key(text: str, model: str) -> str:
    h = hashlib.sha256(f"{PROMPT_VERSION}|{model}|{text}".encode("utf-8")).hexdigest()
    return h[:24]


def _models() -> list[str]:
    """Primary model first, then a fallback for when the primary is overloaded."""
    primary = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-flash-lite-latest")
    return [primary] if fallback in ("", primary) else [primary, fallback]


def _cache_file(text: str) -> Path:
    # Keyed on the text and prompt version only, so a cached answer is reused
    # whichever model produced it.
    return CACHE_DIR / f"{_cache_key(text, 'any')}.json"


def normalise(text: str) -> str:
    """Same reply, same cache entry, whether it came from a file or a pasted textarea."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(l.rstrip() for l in lines).strip()


def parse_reply(text: str, use_cache: bool = True) -> ExtractedQuote:
    text = normalise(text)
    cache_file = _cache_file(text)
    if use_cache and cache_file.exists():
        return ExtractedQuote.model_validate_json(cache_file.read_text(encoding="utf-8"))

    api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Set GOOGLE_API_KEY (or GEMINI_API_KEY) to parse new replies.")

    from google import genai
    from google.genai import errors, types

    # Fail fast on an overloaded model (2 tries, 60 s cap) so the fallback model
    # gets a turn quickly instead of the client retrying for minutes.
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            api_version=os.getenv("GEMINI_API_VERSION", "v1beta"),
            timeout=60_000,
            retry_options=types.HttpRetryOptions(attempts=2, initial_delay=1.0, max_delay=4.0),
        ),
    )
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=ExtractedQuote,
        temperature=0,
    )
    contents = [INSTRUCTIONS, "Supplier reply:\n\"\"\"\n" + text.strip() + "\n\"\"\""]

    last_err: Exception | None = None
    for model in _models():
        try:
            resp = client.models.generate_content(model=model, contents=contents, config=config)
            break
        except errors.ServerError as e:  # 5xx, e.g. model overloaded: try the next model
            last_err = e
        except errors.ClientError as e:
            # 404: model name not on this API. 429: this model's quota is used up.
            # Either way the next model may still work.
            if getattr(e, "code", None) not in (404, 429):
                raise
            last_err = e
    else:
        if getattr(last_err, "code", None) == 429:
            raise RuntimeError("The free Gemini quota for today is used up. The 10 sample replies still work; "
                               "new replies will parse again once the quota resets.")
        raise RuntimeError(f"All Gemini models failed: {last_err}")

    if isinstance(resp.parsed, ExtractedQuote):
        quote = resp.parsed
    else:
        quote = ExtractedQuote.model_validate(json.loads(resp.text))

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(quote.model_dump_json(indent=2), encoding="utf-8")
    return quote
