"""AC-4: consumer-driven contract. The web app (consumer) states the response shape it relies on;
the API (provider) must honour it. Pact file is the evidence both sides share."""
from pathlib import Path

import httpx
import pytest
from pact import Pact, Verifier, match

PACT_DIR = Path(__file__).parents[2] / "reports" / "pacts"
PACT_FILE = PACT_DIR / "claims-web-claims-api.json"
CLAIM_STATUS = r"^(approved|needs_approval)$"


@pytest.fixture(scope="module")
def fresh_pact_file():
    """Start each run from an empty pact file. Every consumer test then MERGES its interaction into it
    (write_file overwrite=False), so no test drops another's interaction and nothing stale survives."""
    PACT_FILE.unlink(missing_ok=True)


def new_pact() -> Pact:
    return Pact("claims-web", "claims-api").with_specification("V4")


def claim_body(amount: str, status: str):
    return {
        "id": match.int(1),
        "employee": match.str("Sam"),
        "amount": match.str(amount),
        "status": match.regex(status, regex=CLAIM_STATUS),
    }


def test_consumer_expects_claim_shape(fresh_pact_file):  # AC-4 consumer side
    pact = new_pact()
    (
        pact.upon_receiving("a claim over the approval limit")
        .with_request("POST", "/claims")
        .with_body({"employee": "Sam", "amount": "600"}, content_type="application/json")
        .will_respond_with(201)
        .with_body(claim_body("600", "needs_approval"), content_type="application/json")
    )
    with pact.serve() as srv:
        r = httpx.post(f"{srv.url}/claims", json={"employee": "Sam", "amount": "600"})
        assert r.status_code == 201
        assert r.json()["status"] in ("approved", "needs_approval")
    pact.write_file(PACT_DIR, overwrite=False)


def test_consumer_expects_exactly_500_approved_shape(fresh_pact_file):  # AC-4 consumer side
    pact = new_pact()
    (
        pact.upon_receiving("a claim of exactly the approval limit")
        .with_request("POST", "/claims")
        .with_body({"employee": "Sam", "amount": "500"}, content_type="application/json")
        .will_respond_with(201)
        .with_body(claim_body("500", "approved"), content_type="application/json")
    )
    with pact.serve() as srv:
        r = httpx.post(f"{srv.url}/claims", json={"employee": "Sam", "amount": "500"})
        assert r.status_code == 201
        assert r.json()["status"] == "approved"
    pact.write_file(PACT_DIR, overwrite=False)


def test_consumer_expects_zero_rejected_shape(fresh_pact_file):  # AC-4 consumer side
    pact = new_pact()
    (
        pact.upon_receiving("a claim of zero")
        .with_request("POST", "/claims")
        .with_body({"employee": "Sam", "amount": "0"}, content_type="application/json")
        .will_respond_with(422)
        .with_body({"detail": match.str("amount must be positive")}, content_type="application/json")
    )
    with pact.serve() as srv:
        r = httpx.post(f"{srv.url}/claims", json={"employee": "Sam", "amount": "0"})
        assert r.status_code == 422
        assert r.json() == {"detail": "amount must be positive"}
    pact.write_file(PACT_DIR, overwrite=False)


def test_provider_honours_pact(live_server):  # AC-4 provider side; runs after the consumer tests above
    verifier = Verifier("claims-api", host="127.0.0.1").add_transport(url=live_server).add_source(PACT_DIR)
    verifier.verify()  # raises on any contract break
    assert verifier.results is not None
