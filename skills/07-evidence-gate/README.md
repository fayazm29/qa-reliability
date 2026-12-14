# 07 · Evidence Gate: devs prove, CI verifies, QA audits

**Stop re-testing. Start verifying.** Developers attach proof for every acceptance criterion; CI produces that proof on the exact commit; the Evidence Sentinel checks the proof is real; QA re-checks only a risk-based sample, like an auditor.

## One story, five kinds of evidence
`story/STORY-101.md`: submit an expense claim (over £500 needs approval).

| AC | What | Evidence | Tool |
|---|---|---|---|
| AC-1 | over £500 needs approval | unit + API + Karate | pytest, TestClient, Karate |
| AC-2 | exactly £500 auto-approved (edge) | unit + e2e | pytest, Playwright (trace kept) |
| AC-3 | zero/negative rejected (negative) | API + Karate | TestClient, Karate |
| AC-4 | response shape the web app relies on | consumer + provider contract | Pact (V4) |
| AC-5 | user submits from the form, sees status | e2e journey | Playwright (trace kept) |

## The single place to check: the pull request
1. `evidence/STORY-101.yml`: the dev's **claim**, mapping each AC to test references.
2. `.github/pull_request_template.md`: dev checklist plus a QA verification box.
3. **Evidence card**: a PR comment written by CI (`sentinel/evidence_sentinel.py`).
4. **Artifacts**: JUnit XML, the Pact file and Playwright traces, kept 90 days per commit.

## What the Sentinel checks, for every criterion
- **present:** evidence is listed
- **from CI:** the referenced test actually ran in this pipeline (a screenshot is not evidence)
- **passing:** not failed, not skipped
- **real:** the test asserts something (`assert`, `expect`, `match`, `status`)
- **fresh:** the run is stamped with the commit under review

Then `evidence/sampling.yml` decides what QA re-checks:
- critical criteria every time
- everything else by probability: tier × evidence strength × area trust
- seeded by the commit SHA, so the draw is auditable but unpredictable

## Run it
```bash
pip install -r requirements.txt && python -m playwright install chromium
curl -sSL -o karate.jar https://github.com/karatelabs/karate/releases/download/v1.5.1/karate-1.5.1.jar
./run_all.sh            # honest PR -> EVIDENCE COMPLETE, exit 0
WEAK=1 ./run_all.sh     # rushed PR -> MORE EVIDENCE NEEDED, exit 1
```

`WEAK=1` swaps in a manifest with four classic bad-evidence patterns. The gate catches all four:
- a smoke test that asserts nothing (AC-1)
- a skipped test (AC-3)
- missing contract evidence (AC-4)
- a screenshot from a laptop (AC-5)

## Not built yet (honest status)
- `/evidence accept` and `/evidence reject` commands that write a sign-off log
- an LLM relevance judge ("does this test really exercise this AC?") calibrated against human labels
- trust scores learned from sample results and production escapes
- one shared ID spine across stories, tests and releases
