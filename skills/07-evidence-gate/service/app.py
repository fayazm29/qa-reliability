"""Expense claims service: the small system under test for the evidence gate demo.

Business rules (STORY-101):
  AC-1  claims over £500 need manager approval
  AC-2  a claim of exactly £500 is auto-approved
  AC-3  the amount must be positive (zero or negative -> 422)
  AC-4  the response shape the web app relies on is a contract (Pact)
  AC-5  a user can submit a claim from the form and see its status
"""
from decimal import Decimal
from itertools import count

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

APPROVAL_LIMIT = Decimal("500")

app = FastAPI(title="claims")
_ids = count(1)
_claims: dict[int, dict] = {}
DECISIONS: list[dict] = []  # every rule decision (input -> outcome), read by the test recorder for the examples table


def decide_status(amount: Decimal) -> str:
    """Pure rule, unit-tested directly. Over the limit needs approval; at or under is approved."""
    if amount <= 0:
        DECISIONS.append({"amount": str(amount), "outcome": "rejected"})
        raise ValueError("amount must be positive")
    outcome = "needs_approval" if amount > APPROVAL_LIMIT else "approved"
    DECISIONS.append({"amount": str(amount), "outcome": outcome})
    return outcome


class ClaimIn(BaseModel):
    employee: str
    amount: Decimal


@app.post("/claims", status_code=201)
def create_claim(claim: ClaimIn):
    try:
        status = decide_status(claim.amount)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    cid = next(_ids)
    _claims[cid] = {"id": cid, "employee": claim.employee, "amount": str(claim.amount), "status": status}
    return _claims[cid]


@app.get("/claims/{cid}")
def get_claim(cid: int):
    if cid not in _claims:
        raise HTTPException(status_code=404, detail="not found")
    return _claims[cid]


@app.post("/_reset")
def reset():
    """Test-only: used by contract provider states."""
    _claims.clear()
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def form():
    return """<!doctype html><html><body>
<h1>Submit a claim</h1>
<label>Name <input id="employee" value="Sam"></label>
<label>Amount <input id="amount" type="number"></label>
<button id="submit">Submit</button>
<p id="status" role="status"></p>
<script>
document.getElementById('submit').onclick = async () => {
  const r = await fetch('/claims', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({employee: document.getElementById('employee').value,
                          amount: document.getElementById('amount').value})});
  const b = await r.json();
  document.getElementById('status').textContent =
    r.ok ? (b.status === 'approved' ? 'Approved' : 'Sent for manager approval') : 'Rejected: amount must be positive';
};
</script></body></html>"""
