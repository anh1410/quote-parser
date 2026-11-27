"""Tests for the deterministic parts (no LLM calls)."""
from datetime import date
from pathlib import Path

from app.compare import compare, matches, price_at
from app.extract import file_to_text
from app.schema import RFQ, ExtractedQuote, PriceBreak, QuoteLine, RFQItem

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
TODAY = date(2026, 11, 27)


def test_xlsx_reader_reads_rows():
    text = file_to_text("x.xlsx", (SAMPLES / "04_goldenbridge_stock.xlsx").read_bytes())
    assert "STM32F103C8T6\tST\t2400\t1.55" in text
    assert "Offer valid 3 days" in text


def test_pdf_reader_gets_prices():
    text = file_to_text("q.pdf", (SAMPLES / "03_electrocomp_quote.pdf").read_bytes())
    assert "STM32F103C8T6" in text and "168.00" in text


def test_part_matching_handles_suffixes():
    assert matches("ESP32-WROOM-32E", "ESP32-WROOM-32E-N4")
    assert matches("stm32f103c8t6", "STM32F103C8T6")
    assert not matches("STM32F103C8T6", "ESP32-WROOM-32E")


def test_price_at_picks_right_tier_and_pack_size():
    line = QuoteLine(part_number="X", price_breaks=[
        PriceBreak(min_qty=100, price=1.85), PriceBreak(min_qty=500, price=1.62), PriceBreak(min_qty=1000, price=1.48)])
    assert price_at(line, 500) == 1.62
    assert price_at(line, 999) == 1.62
    assert price_at(line, 50) == 1.85  # below every tier -> lowest tier
    reel = QuoteLine(part_number="R", price_breaks=[PriceBreak(min_qty=5000, price=380, per_qty=5000)])
    assert abs(price_at(reel, 5000) - 0.076) < 1e-9


def _quote(name, currency, price, moq=None, lead=None, valid="2026-12-10", conditions=()):
    return ExtractedQuote(supplier_name=name, currency=currency, validity_date=valid, lines=[
        QuoteLine(part_number="STM32F103C8T6", moq=moq, lead_time_max_days=lead,
                  price_breaks=[PriceBreak(min_qty=1, price=price)] if price is not None else [],
                  conditions=list(conditions))])


def test_compare_ranks_flags_and_converts():
    rfq = RFQ(items=[RFQItem(part_number="STM32F103C8T6", qty=500, need_within_days=21)])
    quotes = [
        ("a", _quote("Cheap but slow", "USD", 1.0, lead=35)),
        ("b", _quote("Indian", "INR", 168, moq=250, lead=10, conditions=["Prices exclusive of GST @ 18%"])),
        ("c", _quote("Big MOQ", "USD", 1.39, moq=1000, lead=10)),
        ("d", _quote("No price", None, None, lead=7, valid=None)),
        ("e", _quote("Expired", "USD", 1.2, lead=5, valid="2026-11-20")),
        ("f", _quote("Pricier", "INR", 180, lead=7)),
    ]
    part = compare(rfq, quotes, today=TODAY)[0]
    by = {o.supplier_name: o for o in part.offers}

    assert {f.code for f in by["Cheap but slow"].flags} >= {"TOO_SLOW", "FX"}
    assert not by["Cheap but slow"].usable
    assert by["Big MOQ"].order_qty == 1000
    assert "MOQ_ABOVE_NEED" in {f.code for f in by["Big MOQ"].flags}
    assert "TAX_EXTRA" in {f.code for f in by["Indian"].flags}
    assert "NO_PRICE" in {f.code for f in by["No price"].flags}
    assert "EXPIRED" in {f.code for f in by["Expired"].flags}

    # 500 x Rs168 = 84,000 beats 1000 x $1.39 x 84 = 116,760
    assert part.offers[0].supplier_name == "Indian" and part.offers[0].rank == 1
    assert part.recommendation.startswith("Go with Indian")

    # follow-up drafts: winner gets a PI request, others get the right asks
    assert "proforma invoice" in by["Indian"].followup
    assert "We only need 500 pcs" in by["Big MOQ"].followup
    # Big MOQ is cheaper per piece (it only loses on forced quantity), so no "match" ask
    assert "match" not in by["Big MOQ"].followup
    assert "₹168/pc" in by["Pricier"].followup and "match" in by["Pricier"].followup
    assert "best price" in by["No price"].followup
    assert "within 21 days" in by["Cheap but slow"].followup
    assert "expired" in by["Expired"].followup
