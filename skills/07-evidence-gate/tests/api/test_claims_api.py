import pytest
from app import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_over_limit_claim_needs_approval():  # AC-1
    r = client.post("/claims", json={"employee": "Sam", "amount": "750"})
    assert r.status_code == 201
    assert r.json()["status"] == "needs_approval"


@pytest.mark.parametrize("amount", ["0", "-10"])
def test_non_positive_amount_rejected(amount):  # AC-3
    r = client.post("/claims", json={"employee": "Sam", "amount": amount})
    assert r.status_code == 422


@pytest.mark.skip(reason="TODO")
def test_negative_amount_todo():  # WEAK=1 demo: skipped evidence
    pass
