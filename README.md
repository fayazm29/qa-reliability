# QA · AI Reliability Engineering — Portfolio

Five QA problems (plus the evidence gate that ties them together) an autonomous, multi-tenant AI revenue platform actually has —
each with a working, runnable artifact. Built around the kind of brief a company
like this hires for: a platform that handles Voice/SMS/Email/WhatsApp across many
tenants, with an AI agent classifying every conversation, billed by usage.

Live showcase: **[fayazbuilds.com](https://fayazbuilds.com/)** · `web/index.html`

| # | Skill | Problem it solves | Run it |
|---|-------|-------------------|--------|
| 01 | **AI / non-deterministic eval** | Regression-test an AI that never answers identically twice | `python skills/01-ai-eval/run_eval.py regressed` |
| 02 | **Multi-tenant isolation** | Prove no tenant can ever see another's data/API/events | `cd skills/02-tenant-isolation && pytest` |
| 03 | **Billing integrity** | Reconcile metered usage to the invoice, to the penny | `cd skills/03-billing-integrity && pytest` |
| 04 | **Cypress → Playwright** | Migrate E2E only where it improves stability/CI | see `skills/04-e2e-migration/MIGRATION.md` |
| 05 | **CI gates + test health** | Block bad code; make flake/coverage/feedback visible | `python skills/05-ci-quality-gates/test_health.py` |
| 06 | **FORGE** (prototype) | Multi-agent requirements → Playwright/Cucumber BDD (2 of 8 agents) | `cd skills/06-forge && npm install && npx tsx src/run.ts` |
| 07 | **Evidence Gate** | Devs prove, CI verifies, QA audits a risk-based sample instead of re-testing (unit, API, Karate, Pact, Playwright) | `cd skills/07-evidence-gate && ./run_all.sh` (and `WEAK=1`) |

Plus `BUG_REPORT_STANDARD.md` — the manual-testing → permanent-regression handoff.

## Quick start

```bash
pip install pytest
# the differentiator: AI eval catching a real regression but tolerating rephrasing
python skills/01-ai-eval/run_eval.py golden       # exit 0
python skills/01-ai-eval/run_eval.py regressed    # exit 1, blocks the gate

# isolation suite both ways
cd skills/02-tenant-isolation && pytest -q && BUGGY=1 pytest -q; cd -

# billing reconciliation
cd skills/03-billing-integrity && pytest -q; cd -

# test-health metrics
python skills/05-ci-quality-gates/test_health.py
```

## The through-line

Find the bug by hand → write a report an engineer wants to fix → turn it into a
permanent automated regression check. Every artifact here is the third step made
concrete.
