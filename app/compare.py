"""Deterministic part: normalise offers, raise flags, rank suppliers.

No LLM here. Given extracted quotes and the original request, this works out
what each offer would really cost for the quantity you need, what is wrong
with it, and which one to pick.
"""
from __future__ import annotations

import os
import re
from datetime import date, timedelta

from .schema import RFQ, ExtractedQuote, Flag, Offer, PartComparison, QuoteLine, RFQItem

# Illustrative conversion rates to the buyer's currency. Override with QP_FX_USD etc.
DEFAULT_FX_TO_INR = {"INR": 1.0, "USD": 84.0, "EUR": 91.0, "CNY": 11.6, "SGD": 63.0}


def fx_rate(currency: str | None, target: str = "INR") -> float | None:
    if currency is None:
        return None
    if currency == target:
        return 1.0
    if target != "INR":
        return None
    env = os.getenv(f"QP_FX_{currency}")
    if env:
        return float(env)
    return DEFAULT_FX_TO_INR.get(currency)


def norm_pn(pn: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", pn.upper())


def matches(requested: str, quoted: str) -> bool:
    """Quoted part matches if one normalised number contains the other.

    Handles suffix variants like ESP32-WROOM-32E vs ESP32-WROOM-32E-N4.
    """
    a, b = norm_pn(requested), norm_pn(quoted)
    return bool(a) and bool(b) and (a in b or b in a)


def order_qty(item_qty: int, moq: int | None) -> int:
    return max(item_qty, moq or 0)


def price_at(line: QuoteLine, qty: int) -> float | None:
    """Per-piece price at `qty`: the highest tier whose min_qty <= qty."""
    tiers = sorted(line.price_breaks, key=lambda b: b.min_qty)
    chosen = None
    for b in tiers:
        if b.min_qty <= qty:
            chosen = b
    if chosen is None and tiers:
        chosen = tiers[0]  # qty below every tier: supplier's lowest tier applies
    if chosen is None:
        return None
    return chosen.price / max(chosen.per_qty, 1)


def lead_days(line: QuoteLine) -> int | None:
    if line.lead_time_max_days is not None:
        return line.lead_time_max_days
    return line.lead_time_min_days


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def build_offer(source: str, quote: ExtractedQuote, line: QuoteLine, item: RFQItem,
                rfq: RFQ, today: date) -> Offer:
    flags: list[Flag] = []
    qty = order_qty(item.qty, line.moq)
    unit = price_at(line, qty) if line.price_breaks else None
    rate = fx_rate(quote.currency, rfq.currency)
    unit_t = unit * rate if (unit is not None and rate is not None) else None
    total_t = unit_t * qty if unit_t is not None else None
    lt = lead_days(line)
    need = item.need_within_days or rfq.need_within_days
    valid = _parse_date(quote.validity_date)

    if unit is None:
        flags.append(Flag(level="bad", code="NO_PRICE", message="No price given. Supplier is asking for a target price or more details."))
    if line.moq and line.moq > item.qty:
        extra = line.moq - item.qty
        flags.append(Flag(level="warn", code="MOQ_ABOVE_NEED",
                          message=f"MOQ {line.moq:,} is above the {item.qty:,} you need, so you'd buy {extra:,} extra."))
    if valid is not None:
        if valid < today:
            flags.append(Flag(level="bad", code="EXPIRED", message=f"Offer expired on {valid:%d %b}."))
        elif valid - today <= timedelta(days=2):
            days = (valid - today).days
            when = "today" if days == 0 else ("tomorrow" if days == 1 else f"in {days} days")
            flags.append(Flag(level="warn", code="EXPIRES_SOON", message=f"Offer expires {when} ({valid:%d %b}). Decide fast."))
    else:
        if unit is not None:
            flags.append(Flag(level="info", code="NO_VALIDITY", message="No validity date given. Confirm the price still holds before ordering."))
    if lt is not None and need is not None and lt > need:
        flags.append(Flag(level="bad", code="TOO_SLOW", message=f"Lead time up to {lt} days, but you need it within {need}."))
    if lt is None:
        flags.append(Flag(level="info", code="NO_LEAD_TIME", message="No lead time given."))
    if quote.currency and quote.currency != rfq.currency:
        if rate is None:
            flags.append(Flag(level="warn", code="FX_UNKNOWN", message=f"Quoted in {quote.currency}; no conversion rate set."))
        else:
            flags.append(Flag(level="info", code="FX", message=f"Quoted in {quote.currency}, converted at {rate:g} {rfq.currency}/{quote.currency}."))
    if quote.superseded_offer_ignored:
        flags.append(Flag(level="info", code="SUPERSEDED", message="Thread had an older offer; used the latest one."))
    for c in line.conditions:
        low = c.lower()
        if any(k in low for k in ("gst", "tax", "vat")) and any(k in low for k in ("exclu", "extra", "+", "plus", "not incl")):
            flags.append(Flag(level="warn", code="TAX_EXTRA", message=f"{c}: add tax to compare fairly."))
        elif "warrant" in low:
            flags.append(Flag(level="warn", code="WARRANTY", message=c.rstrip(".") + "."))
        elif "advance" in low or "t/t" in low:
            flags.append(Flag(level="info", code="PAYMENT", message=c))

    usable = unit is not None and not any(f.code in ("EXPIRED", "TOO_SLOW") for f in flags)
    return Offer(
        source=source,
        supplier_name=quote.supplier_name,
        part_number_quoted=line.part_number,
        currency=quote.currency,
        order_qty=qty if unit is not None else None,
        unit_price=unit,
        unit_price_target=unit_t,
        total_target=total_t,
        lead_time_days=lt,
        validity_date=quote.validity_date,
        moq=line.moq,
        conditions=line.conditions,
        flags=flags,
        usable=usable,
    )


def compare(rfq: RFQ, quotes: list[tuple[str, ExtractedQuote]], today: date | None = None) -> list[PartComparison]:
    today = today or date.today()
    results: list[PartComparison] = []
    for item in rfq.items:
        offers: list[Offer] = []
        for source, q in quotes:
            for line in q.lines:
                if matches(item.part_number, line.part_number):
                    offers.append(build_offer(source, q, line, item, rfq, today))
                    break
        usable = sorted((o for o in offers if o.usable and o.total_target is not None),
                        key=lambda o: (o.total_target, o.lead_time_days if o.lead_time_days is not None else 999))
        for i, o in enumerate(usable, start=1):
            o.rank = i
        rest = [o for o in offers if o not in usable]
        ordered = usable + rest
        best = usable[0] if usable else None
        for o in ordered:
            o.followup = draft_followup(o, item, best, rfq, today)
        results.append(PartComparison(
            part_number=item.part_number,
            qty=item.qty,
            need_within_days=item.need_within_days or rfq.need_within_days,
            offers=ordered,
            recommendation=_recommend(item, usable, rest, rfq.currency),
        ))
    return results


def _in_currency(amount_target: float, currency: str | None, target: str) -> tuple[float, str]:
    """Convert a buyer-currency amount into the supplier's currency when we can."""
    rate = fx_rate(currency, target) if currency else None
    if rate:
        return amount_target / rate, currency
    return amount_target, target


def _unit(v: float, cur: str) -> str:
    sym = "₹" if cur == "INR" else f"{cur} "
    if v >= 100:
        return f"{sym}{v:,.0f}"
    if v >= 1:
        return f"{sym}{v:,.2f}"
    return f"{sym}{v:.4f}"


def draft_followup(o: Offer, item: RFQItem, best: Offer | None, rfq: RFQ, today: date) -> str | None:
    """Write the next email to this supplier, based only on what is wrong with the offer."""
    codes = {f.code for f in o.flags}
    pn = o.part_number_quoted or item.part_number
    need = item.need_within_days or rfq.need_within_days
    asks: list[str] = []

    if o.rank == 1:
        asks.append(f"Your offer works for us. Please confirm stock for {o.order_qty:,} pcs of {pn} "
                    f"and send a proforma invoice.")
        if "EXPIRES_SOON" in codes:
            asks.append("We'll aim to confirm before the offer expires.")
        if "MOQ_ABOVE_NEED" in codes:
            asks.append(f"Since we only need {item.qty:,}, could you also quote {item.qty:,} pcs?")
    else:
        if "NO_PRICE" in codes:
            if best is not None and best.unit_price_target is not None:
                v, cur = _in_currency(best.unit_price_target, o.currency or best.currency, rfq.currency)
                asks.append(f"For {item.qty:,} pcs of {pn}, we have offers at around {_unit(v, cur)}/pc. "
                            f"Could you share your best price?")
            else:
                asks.append(f"Could you share your best price for {item.qty:,} pcs of {pn}?")
        if "MOQ_ABOVE_NEED" in codes:
            asks.append(f"We only need {item.qty:,} pcs. Could you do {item.qty:,} at a similar price?")
        if "TOO_SLOW" in codes and need is not None:
            asks.append(f"We need these within {need} days. Do you have stock, or a faster option?")
        if "EXPIRED" in codes:
            asks.append("This offer has expired. Could you send an updated price?")
        if (o.usable and best is not None and o is not best and best.unit_price_target is not None
                and o.unit_price_target is not None and best.unit_price_target < o.unit_price_target):
            v, cur = _in_currency(best.unit_price_target, o.currency, rfq.currency)
            asks.append(f"We have another offer at {_unit(v, cur)}/pc for the same quantity. "
                        f"Can you match it or come close?")
        if "EXPIRES_SOON" in codes and "EXPIRED" not in codes:
            hold = today + timedelta(days=5)
            asks.append(f"Could you hold this price until {hold:%d %b}? We're finalising this week.")

    if "NO_VALIDITY" in codes:
        asks.append("How long is this price valid?")
    if "NO_LEAD_TIME" in codes:
        asks.append("What is the lead time?")

    if not asks:
        return None
    sign = rfq.buyer or "Procurement"
    body = "\n".join(f"- {a}" for a in asks) if len(asks) > 1 else asks[0]
    return f"Hi,\n\nThanks for the quote on {pn}.\n\n{body}\n\nThanks,\n{sign}"


def _money(v: float, cur: str) -> str:
    sym = "₹" if cur == "INR" else f"{cur} "
    return f"{sym}{v:,.0f}" if v >= 100 else f"{sym}{v:,.2f}"


def _recommend(item: RFQItem, usable: list[Offer], rest: list[Offer], cur: str) -> str:
    if not usable:
        if not rest:
            return "No supplier quoted this part yet."
        return "No usable offer yet: every quote is missing a price, expired, or too slow. Chase the suppliers below."
    best = usable[0]
    name = best.supplier_name or best.source
    msg = (f"Go with {name}: {_money(best.total_target, cur)} for {best.order_qty:,} pcs "
           f"({_unit(best.unit_price_target, cur)}/pc)")
    if best.lead_time_days == 0:
        msg += ", in stock and ships today"
    elif best.lead_time_days is not None:
        msg += f", arrives in about {best.lead_time_days} days"
    msg += "."
    if len(usable) > 1:
        second = usable[1]
        diff = second.total_target - best.total_target
        msg += f" Next best is {second.supplier_name or second.source}, {_money(diff, cur)} more."
    warns = [f for f in best.flags if f.level in ("warn", "bad")]
    if warns:
        msg += " Watch out: " + " ".join(f.message for f in warns)
    return msg
