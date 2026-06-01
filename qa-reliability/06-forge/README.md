# FORGE — Feature-Oriented Requirements-to-Gherkin Engine

A multi-agent test-generation pipeline. Plain-English requirements go in;
executable Playwright + Cucumber BDD artifacts come out.

> **Status: prototype — 2 of 8 agents built and runnable.** The first two agents
> of the assembly line work end-to-end. The remaining six are designed but not
> built, and are labelled as such throughout. Nothing here is presented as a
> deployed product.

> **Credit.** The assembly-line framing is inspired by Gaurav Sharma's publicly
> shared *TAAL* concept. FORGE is an independent implementation of that idea on a
> TypeScript / Playwright / Cucumber stack, with its own design and naming. It is
> not TAAL and is not affiliated with it.

## What runs today

```
requirement (plain English)
        │
        ▼
  ┌──────────────┐   Gherkin .feature
  │ Feature Agent │ ───────────────────┐
  └──────────────┘                     ▼
                              ┌────────────────────────┐   Playwright + Cucumber
                              │ Step Definition Agent   │ ── step definition stubs
                              └────────────────────────┘
```

- **Feature Agent** — turns a requirement + app context into a Gherkin
  `.feature` file: one happy-path scenario plus one negative scenario per
  business rule (the coverage teams usually skip).
- **Step Definition Agent** — turns that Gherkin into TypeScript Playwright +
  Cucumber step stubs, with quoted values lifted into `{string}` parameters and
  duplicate steps de-duplicated.

The two are chained by a small **Orchestrator** — the assembly-line handoff in
miniature.

## Run it

```bash
cd skills/06-forge
npm install            # installs tsx (dev runner)
npx tsx src/run.ts     # generates artifacts into ./output and prints them
npx tsx src/forge.test.ts   # 9 generation assertions, all green
```

No API key required. The demo uses a `DeterministicBrain` so output is stable and
the prototype runs offline. To use the real model, swap it for `ClaudeBrain`
(see `src/forge.ts`) — same `Brain` interface, so the agents don't change.

## Designed but NOT built (the other six agents)

These follow the same `Brain`-backed agent pattern and would chain off the
Orchestrator. They are **not implemented**:

| Agent | Responsibility | Status |
|-------|----------------|--------|
| POM Agent | Generate Page Object Model classes | designed, not built |
| Locator / Inspector Agent | Inspect the live DOM (Playwright MCP) for stable locators | designed, not built |
| Code Review Agent | Review generated code against standards | designed, not built |
| Script Healer Agent | Repair flaky/broken locators on failure | designed, not built |
| Execution Agent | Run the suite, capture artifacts | designed, not built |
| Report Agent | Rich reports, trends, recommendations | designed, not built |

The build order (happy path first — Feature → Step Definition → POM) matches the
recommended sequence for this kind of pipeline: prove the generation core before
adding live-DOM inspection or self-healing.

## Where this fits the toolkit

Maps to the **"Test generation"** capability gap in the portfolio context doc
(generate test artifacts from requirements). Honest status: **In design /
prototype** — not Live. The two built agents are runnable code; the pipeline as a
whole is not a finished product.
