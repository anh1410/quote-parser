"""Score the parser against the hand-labelled answers in samples/answers.json.

Usage (from the project root):
    python -m evals.run_eval            # uses cached parses when available
    python -m evals.run_eval --fresh    # re-calls the model for every sample

Checks six fields per (sample, part): part found, currency, MOQ, lead time,
validity date and per-piece price at the quantity you'd actually order.
Writes evals/RESULTS.md.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.compare import lead_days, matches, order_qty, price_at
from app.extract import file_to_text
from app.parse import parse_reply

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
FIELDS = ["found", "currency", "moq", "lead_time_days", "validity_date", "unit_price"]


def close(a, b, rel=0.02) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if b == 0:
        return abs(a) < 1e-9
    return abs(a - b) / abs(b) <= rel


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fresh", action="store_true", help="ignore the cache and call the model again")
    args = ap.parse_args()

    answers = json.loads((SAMPLES / "answers.json").read_text(encoding="utf-8"))["samples"]
    rfq = {i["part_number"]: i for i in json.loads((SAMPLES / "rfq.json").read_text(encoding="utf-8"))["items"]}

    parsed_cache: dict[str, object] = {}
    rows = []
    for a in answers:
        f = a["file"]
        if f not in parsed_cache:
            text = file_to_text(f, (SAMPLES / f).read_bytes())
            parsed_cache[f] = parse_reply(text, use_cache=not args.fresh)
        q = parsed_cache[f]
        line = next((l for l in q.lines if matches(a["part_number"], l.part_number)), None)
        got = {"found": line is not None, "currency": None, "moq": None,
               "lead_time_days": None, "validity_date": None, "unit_price": None}
        if line is not None:
            qty = order_qty(rfq[a["part_number"]]["qty"], line.moq)
            got.update(currency=q.currency, moq=line.moq, lead_time_days=lead_days(line),
                       validity_date=q.validity_date,
                       unit_price=price_at(line, qty) if line.price_breaks else None)
        ok = {
            "found": got["found"],
            "currency": got["currency"] == a["currency"],
            "moq": got["moq"] == a["moq"],
            "lead_time_days": got["lead_time_days"] == a["lead_time_days"],
            "validity_date": got["validity_date"] == a["validity_date"],
            "unit_price": close(got["unit_price"], a["unit_price"]),
        }
        rows.append((a, got, ok))

    n = len(rows)
    per_field = {k: sum(r[2][k] for r in rows) for k in FIELDS}
    total_ok = sum(per_field.values())
    total = n * len(FIELDS)

    lines = ["# Eval results", "",
             f"{n} (sample, part) pairs from {len(parsed_cache)} supplier replies, {len(FIELDS)} fields each.", "",
             f"**Overall: {total_ok}/{total} fields correct ({100 * total_ok / total:.0f}%)**", "",
             "| Field | Correct |", "|---|---|"]
    for k in FIELDS:
        lines.append(f"| {k} | {per_field[k]}/{n} |")
    lines += ["", "## Misses", ""]
    misses = 0
    for a, got, ok in rows:
        for k in FIELDS:
            if not ok[k]:
                misses += 1
                want = True if k == "found" else a.get(k)
                lines.append(f"- `{a['file']}` / {a['part_number']} / **{k}**: expected `{want}`, got `{got[k]}`")
    if not misses:
        lines.append("None.")
    out = "\n".join(lines) + "\n"
    (ROOT / "evals" / "RESULTS.md").write_text(out, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
