"""
Billing integrity: usage metering ↔ invoice reconciliation
===========================================================

The problem (DeepBlue OS):
    The platform meters three usage streams — LLM tokens, voice minutes, SMS —
    then bills the tenant. If metered usage and the invoice ever disagree, the
    company either loses money silently or overcharges customers. Both are bad.
    "Close enough" fails: money is computed in exact decimals, never floats.

This module reconciles raw usage events against the invoice line items and the
final total, and reports any discrepancy down to the penny.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, getcontext

getcontext().prec = 28  # never let float rounding touch money

# Price book (per unit), in GBP. Stripe test clocks would drive these in prod.
PRICE_BOOK = {
    "llm_tokens": Decimal("0.000002"),   # per token
    "voice_minutes": Decimal("0.015"),   # per minute
    "sms": Decimal("0.04"),              # per message
}


@dataclass(frozen=True)
class UsageEvent:
    tenant_id: str
    metric: str            # one of PRICE_BOOK keys
    quantity: Decimal


@dataclass(frozen=True)
class InvoiceLine:
    metric: str
    quantity: Decimal
    amount: Decimal        # what the billing system actually charged


@dataclass(frozen=True)
class Invoice:
    tenant_id: str
    lines: list[InvoiceLine]
    total: Decimal


@dataclass
class Discrepancy:
    metric: str
    kind: str              # "quantity" | "amount" | "total" | "unknown_metric"
    expected: Decimal
    actual: Decimal

    @property
    def delta(self) -> Decimal:
        return (self.actual - self.expected)


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def expected_amount(metric: str, quantity: Decimal) -> Decimal:
    return _money(PRICE_BOOK[metric] * quantity)


def reconcile(usage: list[UsageEvent], invoice: Invoice) -> list[Discrepancy]:
    """Return every place metered usage and the invoice disagree.
    An empty list means the invoice is provably correct."""
    discrepancies: list[Discrepancy] = []

    # 1. Aggregate metered usage by metric.
    metered: dict[str, Decimal] = {}
    for e in usage:
        if e.metric not in PRICE_BOOK:
            discrepancies.append(Discrepancy(e.metric, "unknown_metric",
                                             Decimal("0"), e.quantity))
            continue
        metered[e.metric] = metered.get(e.metric, Decimal("0")) + e.quantity

    invoiced = {ln.metric: ln for ln in invoice.lines}

    # 2. Every metered metric must appear on the invoice with the right qty + amount.
    for metric, qty in metered.items():
        line = invoiced.get(metric)
        if line is None:
            discrepancies.append(Discrepancy(metric, "quantity", qty, Decimal("0")))
            continue
        if line.quantity != qty:
            discrepancies.append(Discrepancy(metric, "quantity", qty, line.quantity))
        exp_amt = expected_amount(metric, qty)
        if line.amount != exp_amt:
            discrepancies.append(Discrepancy(metric, "amount", exp_amt, line.amount))

    # 3. No phantom line items the meter never saw.
    for metric in invoiced:
        if metric not in metered and metric in PRICE_BOOK:
            discrepancies.append(Discrepancy(metric, "quantity",
                                             Decimal("0"), invoiced[metric].quantity))

    # 4. The total must equal the sum of correct line amounts.
    expected_total = sum(
        (expected_amount(m, q) for m, q in metered.items()),
        start=Decimal("0"),
    )
    if invoice.total != _money(expected_total):
        discrepancies.append(Discrepancy("__total__", "total",
                                         _money(expected_total), invoice.total))

    return discrepancies
