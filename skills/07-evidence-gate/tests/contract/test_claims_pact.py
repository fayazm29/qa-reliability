"""AC-4: consumer-driven contract. The web app (consumer) states the response shape it relies on;
the API (provider) must honour it. Pact file is the evidence both sides share."""
from pathlib import Path

import httpx
from pact import Pact, Verifier, match

PACT_DIR = Path(__file__).parents[2] / "reports" / "pacts"


def test_consumer_expects_claim_shape():  # AC-4 consumer side
    pact = Pact("claims-web", "claims-api").with_specification("V4")
    (
        pact.upon_receiving("a claim over the approval limit")
        .with_request("POST", "/claims")
        .with_body({"employee": "Sam", "amount": "600"}, content_type="application/json")
        .will_respond_with(201)
        .with_body(
            {
                "id": match.int(1),
                "employee": match.str("Sam"),
                "amount": match.str("600"),
                "status": match.regex("needs_approval", regex=r"^(approved|needs_approval)$"),
            },
            content_type="application/json",
        )
    )
    with pact.serve() as srv:
        r = httpx.post(f"{srv.url}/claims", json={"employee": "Sam", "amount": "600"})
        assert r.status_code == 201
        assert r.json()["status"] in ("approved", "needs_approval")
    pact.write_file(PACT_DIR, overwrite=True)


def test_provider_honours_pact(live_server):  # AC-4 provider side
    verifier = Verifier("claims-api", host="127.0.0.1").add_transport(url=live_server).add_source(PACT_DIR)
    verifier.verify()  # raises on any contract break
    assert verifier.results is not None
