from decimal import Decimal

import pytest
from app import decide_status


def test_over_limit_needs_approval():  # AC-1
    assert decide_status(Decimal("500.01")) == "needs_approval"


def test_exactly_limit_is_approved():  # AC-2
    assert decide_status(Decimal("500")) == "approved"


def test_non_positive_raises():  # AC-3 (supporting)
    with pytest.raises(ValueError):
        decide_status(Decimal("0"))


def test_over_limit_smoke():  # WEAK=1 demo: runs green, proves nothing
    decide_status(Decimal("900"))
