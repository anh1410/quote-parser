"""FastAPI app: one page UI plus a small JSON API."""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .compare import compare
from .extract import file_to_text
from .parse import parse_reply
from .schema import RFQ, ExtractedQuote, PartComparison

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
STATIC = ROOT / "static"

app = FastAPI(title="Quote Parser", version="0.1.0")


class Reply(BaseModel):
    name: str
    text: str


class CompareRequest(BaseModel):
    rfq: RFQ
    replies: list[Reply]
    today: str | None = None


class ParsedReply(BaseModel):
    name: str
    quote: ExtractedQuote | None
    error: str | None = None


class CompareResponse(BaseModel):
    parsed: list[ParsedReply]
    parts: list[PartComparison]


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/samples")
def samples() -> dict:
    """The demo's sample replies (as text) and request."""
    rfq = json.loads((SAMPLES / "rfq.json").read_text(encoding="utf-8"))
    files = sorted(p for p in SAMPLES.iterdir()
                   if p.suffix in (".txt", ".pdf", ".xlsx") and p.name[0].isdigit())
    replies = [{"name": p.name, "text": file_to_text(p.name, p.read_bytes())} for p in files]
    return {"rfq": rfq, "replies": replies, "today": os.getenv("QP_DEMO_TODAY", "2026-11-27")}


@app.post("/api/extract")
async def extract(file: UploadFile = File(...)) -> dict:
    data = await file.read()
    if len(data) > 5_000_000:
        raise HTTPException(413, "File too large (max 5 MB).")
    try:
        text = file_to_text(file.filename or "upload.txt", data)
    except Exception as e:  # unreadable file
        raise HTTPException(400, f"Could not read {file.filename}: {e}")
    return {"name": file.filename, "text": text}


@app.post("/api/parse")
def parse(reply: Reply) -> ParsedReply:
    try:
        return ParsedReply(name=reply.name, quote=parse_reply(reply.text))
    except Exception as e:
        return ParsedReply(name=reply.name, quote=None, error=str(e))


@app.post("/api/compare")
def run_compare(req: CompareRequest) -> CompareResponse:
    if not req.replies:
        raise HTTPException(400, "Add at least one supplier reply.")

    def one(r: Reply) -> ParsedReply:
        try:
            return ParsedReply(name=r.name, quote=parse_reply(r.text))
        except Exception as e:
            return ParsedReply(name=r.name, quote=None, error=str(e))

    with ThreadPoolExecutor(max_workers=4) as pool:
        parsed = list(pool.map(one, req.replies))

    today = date.fromisoformat(req.today) if req.today else date.today()
    quotes = [(p.name, p.quote) for p in parsed if p.quote is not None]
    return CompareResponse(parsed=parsed, parts=compare(req.rfq, quotes, today=today))
