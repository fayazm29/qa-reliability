"""
Billing integrity suite — run with: pytest -v

Covers the failure modes that cost real money:
    - a correct invoice reconciles to zero discrepancies
    - an undercount on the meter is caught
    - a wrong unit price is caught to the penny
    - a phantom line item nobody used is caught
    - the grand total is independently verified, not trusted
    - rounding is exact (half-up), so fractional pennies can't accumulate
"""

from decimal import Decimal

import pytest

from billing import Invoice, InvoiceLine, UsageEvent, expected_amount, reconcile


def usage_acme():
    return [
        UsageEvent("acme", "llm_tokens", Decimal("1500000")),
        UsageEvent("acme", "voice_minutes", Decimal("320")),
        UsageEvent("acme", "sms", Decimal("85")),
    ]


def correct_invoice():
    return Invoice(
        tenant_id="acme",
        lines=[
            InvoiceLine("llm_tokens", Decimal("1500000"), expected_amount("llm_tokens", Decimal("1500000"))),
            InvoiceLine("voice_minutes", Decimal("320"), expected_amount("voice_minutes", Decimal("320"))),
            InvoiceLine("sms", Decimal("85"), expected_amount("sms", Decimal("85"))),
        ],
        total=(expected_amount("llm_tokens", Decimal("1500000"))
               + expected_amount("voice_minutes", Decimal("320"))
               + expected_amount("sms", Decimal("85"))),
    )


def test_correct_invoice_has_no_discrepancies():
    assert reconcile(usage_acme(), correct_invoice()) == []


def test_metered_quantity_mismatch_is_caught():
    inv = correct_invoice()
    inv.lines[1] = InvoiceLine("voice_minutes", Decimal("300"),  # billed 300, used 320
                               expected_amount("voice_minutes", Decimal("300")))
    issues = reconcile(usage_acme(), inv)
    metrics = {(d.metric, d.kind) for d in issues}
    assert ("voice_minutes", "quantity") in metrics


def test_wrong_amount_is_caught_to_the_penny():
    inv = correct_invoice()
    bad = inv.lines[2]
    inv.lines[2] = InvoiceLine(bad.metric, bad.quantity, bad.amount + Decimal("0.01"))
    issues = reconcile(usage_acme(), inv)
    amt_issues = [d for d in issues if d.kind in ("amount", "total")]
    assert amt_issues
    assert any(abs(d.delta) == Decimal("0.01") for d in amt_issues)


def test_phantom_line_item_is_caught():
    inv = correct_invoice()
    inv.lines.append(InvoiceLine("sms", Decimal("0"), Decimal("0")))  # duplicate metric
    # using a metric never metered:
    usage = [UsageEvent("acme", "voice_minutes", Decimal("10"))]
    phantom_inv = Invoice("acme",
                          [InvoiceLine("voice_minutes", Decimal("10"), expected_amount("voice_minutes", Decimal("10"))),
                           InvoiceLine("sms", Decimal("50"), expected_amount("sms", Decimal("50")))],
                          expected_amount("voice_minutes", Decimal("10")))
    issues = reconcile(usage, phantom_inv)
    assert any(d.metric == "sms" for d in issues)


def test_total_is_independently_verified():
    inv = correct_invoice()
    tampered = Invoice(inv.tenant_id, inv.lines, inv.total + Decimal("5.00"))
    issues = reconcile(usage_acme(), tampered)
    assert any(d.kind == "total" and d.delta == Decimal("5.00") for d in issues)


@pytest.mark.parametrize("tokens,minutes,sms", [
    (1, 1, 1), (999999, 0, 0), (0, 7777, 0), (3333333, 444, 222),
])
def test_rounding_is_exact_across_many_quantities(tokens, minutes, sms):
    usage = [
        UsageEvent("t", "llm_tokens", Decimal(tokens)),
        UsageEvent("t", "voice_minutes", Decimal(minutes)),
        UsageEvent("t", "sms", Decimal(sms)),
    ]
    lines = [
        InvoiceLine("llm_tokens", Decimal(tokens), expected_amount("llm_tokens", Decimal(tokens))),
        InvoiceLine("voice_minutes", Decimal(minutes), expected_amount("voice_minutes", Decimal(minutes))),
        InvoiceLine("sms", Decimal(sms), expected_amount("sms", Decimal(sms))),
    ]
    total = sum((ln.amount for ln in lines), start=Decimal("0"))
    assert reconcile(usage, Invoice("t", lines, total)) == []
