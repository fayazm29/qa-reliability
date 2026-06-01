# Cypress → Playwright Migration: When and Why

The admin portal is already on Playwright; the frontend is still on Cypress. The
brief is **not** "rewrite everything" — it's *migrate where it improves stability,
debuggability, or CI performance.* So the first deliverable is a decision rule, not
a pile of rewritten specs.

## The decision rule

Migrate a Cypress spec when it hits one or more of these, in priority order:

1. **It flakes.** If a spec relies on `cy.wait(<fixed ms>)` or implicit retry to
   paper over async timing, Playwright's web-first assertions usually fix it
   outright. Flake reduction is the strongest reason to move.
2. **It needs multi-tab, multi-origin, or multiple browser contexts.** Cypress is
   single-tab by design; cross-tenant or auth-handoff journeys fight the framework.
   Playwright handles these natively.
3. **It's slow in CI.** Playwright runs specs in parallel workers out of the box
   and shards cleanly across CI machines.
4. **It's hard to debug when it fails on CI.** Playwright's trace viewer replays the
   run step-by-step with DOM snapshots and network. This alone pays for the move on
   high-value journeys.

Leave a spec on Cypress when it's stable, fast, single-tab, and rarely touched.
Migration has a cost; spend it where it returns.

## What actually changes (mapping)

| Concern | Cypress | Playwright | Why it's better |
|---|---|---|---|
| Waiting | `cy.wait('@alias')` / fixed ms | `await expect(locator).toBeVisible()` | Retries the *condition*, not the clock |
| Locators | `[data-cy=...]` | `getByRole` / `getByLabel` + `getByTestId` | Accessibility-aligned, survives markup churn |
| API seeding | `cy.request(...)` | `request.newContext()` | Independent of page; cleaner setup/teardown |
| Failure triage | screenshots + video | trace viewer (DOM + network replay) | Root-cause without re-running |
| Parallelism | paid dashboard / plugins | built-in workers + sharding | Faster CI, no extra service |

## Migration order for the critical journeys

The brief names: onboarding, billing, workflow creation, inbox, contact management.
Recommended sequence (riskiest-flake-first):

1. **Onboarding → inbox** (this folder) — longest async chain, most flake-prone.
2. **Billing** — multi-step, money-sensitive; trace viewer earns its keep here.
3. **Workflow creation** — moderate; migrate alongside #1 since they overlap.
4. **Inbox** — covered as the tail of #1; harden separately.
5. **Contact management** — usually stable CRUD; migrate last, or leave on Cypress.

## Guardrail

Don't migrate and delete in one PR. Run both suites in parallel for one release so
the Playwright version proves itself green on real CI before the Cypress spec is
retired. A migration that trades a flaky-but-known test for a flaky-and-new one is
a regression in disguise.
