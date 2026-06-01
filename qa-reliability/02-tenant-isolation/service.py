"""
A deliberately small multi-tenant service — just enough surface area to prove
isolation tests catch the failure modes that leak one customer's data to another.

Three boundaries are modelled, because all three leak independently in real systems:
    1. DATA      — querying records returns only your tenant's rows
    2. API       — fetching a record by ID you don't own is denied (not 200-with-data)
    3. EVENTS    — an event emitted by tenant A is never routed to tenant B

The `BUGGY` flag flips in two real-world isolation bugs so the test suite has
something to catch. Set BUGGY=False and the suite goes green.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# Toggle via env so the same code can demo both states: BUGGY=1 python ...
BUGGY = os.environ.get("BUGGY", "0") == "1"


@dataclass
class Record:
    id: str
    tenant_id: str
    payload: dict


@dataclass
class Event:
    id: str
    tenant_id: str
    kind: str


class MultiTenantStore:
    def __init__(self) -> None:
        self._records: dict[str, Record] = {}
        self._event_log: list[Event] = []
        # subscriber: tenant_id -> received events
        self._inboxes: dict[str, list[Event]] = {}

    # --- DATA boundary ---------------------------------------------------
    def create_record(self, tenant_id: str, record_id: str, payload: dict) -> Record:
        rec = Record(id=record_id, tenant_id=tenant_id, payload=payload)
        self._records[record_id] = rec
        return rec

    def list_records(self, tenant_id: str) -> list[Record]:
        if BUGGY:
            # BUG #1: forgot the tenant filter — returns everyone's records.
            return list(self._records.values())
        return [r for r in self._records.values() if r.tenant_id == tenant_id]

    # --- API boundary ----------------------------------------------------
    def get_record(self, tenant_id: str, record_id: str) -> Record | None:
        rec = self._records.get(record_id)
        if rec is None:
            return None
        if rec.tenant_id != tenant_id:
            # Correct behaviour: deny — pretend it doesn't exist (no info leak).
            return None
        return rec

    # --- EVENT routing boundary -----------------------------------------
    def subscribe(self, tenant_id: str) -> None:
        self._inboxes.setdefault(tenant_id, [])

    def emit(self, tenant_id: str, kind: str, event_id: str) -> None:
        evt = Event(id=event_id, tenant_id=tenant_id, kind=kind)
        self._event_log.append(evt)
        for subscriber in self._inboxes:
            if BUGGY:
                # BUG #2: broadcasts to all subscribers regardless of tenant.
                self._inboxes[subscriber].append(evt)
            elif subscriber == tenant_id:
                self._inboxes[subscriber].append(evt)

    def inbox(self, tenant_id: str) -> list[Event]:
        return self._inboxes.get(tenant_id, [])
