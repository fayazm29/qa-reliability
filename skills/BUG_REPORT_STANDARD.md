# Bug Report Standard

The brief asks for "clear, reproducible bug reports that engineers actually want to
fix — with steps, expected vs. actual, environment details, and severity, not just
'it doesn't work'." This is the template I use, plus a worked example against a
DeepBlue-style flow.

## Template

```
Title: [Component] Concise symptom — what's broken, where

Severity: S1 Critical | S2 Major | S3 Minor | S4 Trivial
Priority: P0 | P1 | P2 (business urgency, set with the team)

Environment:
  - Build / commit:
  - Browser / OS (if frontend):
  - Tenant ID / account state:
  - Feature flags:

Preconditions:
  - The exact state the system must be in before the steps.

Steps to reproduce:
  1.
  2.
  3.

Expected result:
  - What should happen, and why (link to spec/ticket if there is one).

Actual result:
  - What actually happened. Include the response, status code, and any error.

Evidence:
  - Network tab entry (request + response), console error, screenshot/trace,
    correlation/trace ID for backend logs.

Frontend vs backend assessment:
  - My read on where the fault lives, and the evidence for it. (e.g. "API returns
    200 with correct data, UI renders empty list → frontend rendering bug")

Reproducibility:
  - Always | Intermittent (X of N) | Once
```

## Worked example

```
Title: [Inbox] New conversation classified as new_lead does not appear until manual refresh

Severity: S2 Major
Priority: P1

Environment:
  - Build / commit: web@a3f91c2, api@b7d0e4f
  - Browser / OS: Chrome 125 / macOS 14.5
  - Tenant ID: acme-1717000000 (freshly provisioned)
  - Feature flags: realtime_inbox=on

Preconditions:
  - Tenant has an active workflow with trigger=inbound_call.
  - Inbox tab is open and focused.

Steps to reproduce:
  1. With the inbox open, POST /api/_test/simulate-call for the tenant with a
     transcript that classifies as new_lead.
  2. Observe the inbox without refreshing.
  3. Wait 30 seconds.

Expected result:
  - Per the realtime spec, the conversation row appears within ~2s of the
    classifier emitting conversation.created (websocket push).

Actual result:
  - Row never appears. A manual page refresh shows it correctly classified as
    new_lead, so the data is persisted — only the live update is missing.

Evidence:
  - Network tab: websocket frame conversation.created IS received (payload
    attached), but no DOM update follows.
  - Console: no error.
  - Backend trace ID 7c1a... confirms classify + persist succeeded.

Frontend vs backend assessment:
  - Backend is healthy: event emitted, record persisted, REST fetch correct.
    The websocket frame arrives client-side but isn't applied to inbox state.
    → Frontend: realtime reducer likely not subscribed for the new_lead intent,
      or the row keying drops the optimistic insert. Backend not implicated.

Reproducibility:
  - Always (5 of 5).
```

This is the report that becomes a permanent regression check (skill 04's
`onboarding.spec.ts` step 5 is exactly this assertion) — the handoff from
"I found this" to "now it can never silently come back."
