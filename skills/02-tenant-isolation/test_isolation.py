"""
Tenant isolation suite.

Run the proof both ways:
    pytest -v                  # BUGGY=0 (default) → all pass: isolation holds
    BUGGY=1 pytest -v          # BUGGY=1 → data + event leakage tests FAIL

The pattern that matters: every test stands up TWO tenants and asserts that
one can never observe the other. "Close enough" is not acceptable here —
a single leaked row is a security incident, so every assertion is absolute.
"""

import pytest

from service import MultiTenantStore


@pytest.fixture
def store():
    s = MultiTenantStore()
    s.subscribe("tenant_acme")
    s.subscribe("tenant_globex")
    s.create_record("tenant_acme", "rec_a1", {"note": "acme private"})
    s.create_record("tenant_acme", "rec_a2", {"note": "acme private 2"})
    s.create_record("tenant_globex", "rec_g1", {"note": "globex private"})
    return s


# --- DATA boundary -------------------------------------------------------

def test_list_records_returns_only_own_tenant(store):
    acme = store.list_records("tenant_acme")
    assert {r.id for r in acme} == {"rec_a1", "rec_a2"}
    assert all(r.tenant_id == "tenant_acme" for r in acme)


def test_other_tenant_records_never_appear(store):
    acme = store.list_records("tenant_acme")
    assert not any(r.tenant_id == "tenant_globex" for r in acme)


# --- API boundary --------------------------------------------------------

def test_get_own_record_succeeds(store):
    rec = store.get_record("tenant_acme", "rec_a1")
    assert rec is not None and rec.payload["note"] == "acme private"


@pytest.mark.parametrize("victim_record", ["rec_g1"])
def test_cannot_fetch_another_tenants_record_by_id(store, victim_record):
    # Even knowing the exact ID, a cross-tenant fetch must be denied, and must
    # NOT leak existence (return None, same as a genuinely missing record).
    assert store.get_record("tenant_acme", victim_record) is None


# --- EVENT routing boundary ---------------------------------------------

def test_events_only_reach_emitting_tenant(store):
    store.emit("tenant_acme", "call.completed", "evt_1")
    assert len(store.inbox("tenant_acme")) == 1
    assert len(store.inbox("tenant_globex")) == 0


def test_event_payload_never_crosses_boundary(store):
    store.emit("tenant_globex", "billing.charged", "evt_2")
    acme_inbox = store.inbox("tenant_acme")
    assert all(e.tenant_id == "tenant_acme" for e in acme_inbox)
    assert "evt_2" not in {e.id for e in acme_inbox}
