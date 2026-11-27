"""Data shapes.

`ExtractedQuote` is exactly what the LLM must return (kept flat and simple so
structured output is reliable). Everything derived from it, such as per-piece
prices or flags, is computed in plain Python so it is deterministic and testable.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


# ---------- what the LLM returns ----------

class PriceBreak(BaseModel):
    min_qty: int = Field(description="Smallest order quantity this price applies to. Use 1 if the quote gives a single price with no quantity.")
    price: float = Field(description="Price exactly as written, without currency symbols.")
    per_qty: int = Field(default=1, description="How many pieces this price covers. 1 for a per-piece price, 5000 for 'per reel of 5000', etc.")


class QuoteLine(BaseModel):
    part_number: str = Field(description="Manufacturer part number exactly as written by the supplier.")
    manufacturer: str | None = None
    description: str | None = None
    price_breaks: list[PriceBreak] = Field(default_factory=list, description="Empty if the supplier did not give a price.")
    moq: int | None = Field(default=None, description="Minimum order quantity in pieces, if stated or clearly implied (for example '200+' as the lowest tier, or 'min 1 reel of 5000' = 5000).")
    lead_time_min_days: int | None = Field(default=None, description="Lower end of the lead time in calendar days. 'Stock, ships same day' = 0. '1 wk' = 7.")
    lead_time_max_days: int | None = Field(default=None, description="Upper end of the lead time in calendar days. '2-3 weeks' = 21. '4-5 weeks' = 35.")
    lead_time_text: str | None = Field(default=None, description="Lead time exactly as the supplier wrote it.")
    stock_qty: int | None = None
    conditions: list[str] = Field(default_factory=list, description="Anything that changes the real cost or risk: advance payment, tax excluded, incoterms, no warranty, full tray/reel only, price may change, etc. Short phrases.")


class ExtractedQuote(BaseModel):
    supplier_name: str | None = Field(default=None, description="Company name of the supplier sending the quote.")
    quote_date: str | None = Field(default=None, description="Date of the latest offer in YYYY-MM-DD.")
    currency: str | None = Field(default=None, description="ISO 4217 code: USD, INR, EUR, CNY... null if no price is given.")
    validity_date: str | None = Field(default=None, description="Last day the offer is valid, YYYY-MM-DD. Resolve relative phrases ('valid 7 days', 'confirm by friday', 'this month') against quote_date.")
    validity_text: str | None = None
    lines: list[QuoteLine] = Field(default_factory=list)
    superseded_offer_ignored: bool = Field(default=False, description="True if the message contains an older offer that was replaced by a newer one, and you used only the newer one.")
    notes: str | None = Field(default=None, description="One short sentence on anything ambiguous.")


# ---------- request side ----------

class RFQItem(BaseModel):
    part_number: str
    qty: int
    need_within_days: int | None = None


class RFQ(BaseModel):
    buyer: str | None = None
    currency: str = "INR"
    need_within_days: int | None = None
    items: list[RFQItem]


# ---------- derived, computed in Python ----------

class Flag(BaseModel):
    level: str  # "bad" | "warn" | "info"
    code: str
    message: str


class Offer(BaseModel):
    """One supplier's offer for one requested part, normalised."""
    source: str
    supplier_name: str | None
    part_number_quoted: str
    currency: str | None
    order_qty: int | None
    unit_price: float | None
    unit_price_target: float | None
    total_target: float | None
    lead_time_days: int | None
    validity_date: str | None
    moq: int | None
    conditions: list[str]
    flags: list[Flag]
    usable: bool
    rank: int | None = None
    followup: str | None = None  # ready-to-send reply to this supplier


class PartComparison(BaseModel):
    part_number: str
    qty: int
    need_within_days: int | None
    offers: list[Offer]
    recommendation: str
