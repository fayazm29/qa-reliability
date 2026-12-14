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

## QA sign-off: accept or reject (the human gate)
QA writes a PR review comment (Files changed → Review changes → Comment):
- `/evidence accept AC-1:ok AC-4:ok AC-5:ok` gives a result for every criterion the card sampled. This sets **evidence-signoff = success** on that commit and posts the sign-off record (who, when, commit, sample results). That comment is the audit trail.
- `/evidence reject <reason>` sets **evidence-signoff = failure**, adds the label `evidence: more needed`, and tells the developer exactly what's missing.

Safety rules (`sentinel/signoff.py`, `evidence/signoff-policy.yml`):
- only listed approvers can sign off
- authors can't sign off their own PR in team repos
- accept is refused unless the card for **this** commit is complete
- every sampled criterion needs a result, and a `:fail` turns the accept into a reject
- every new push resets the sign-off to pending

Protect `main` by requiring both `evidence` (the robot gate) and `evidence-signoff` (the human gate).

## Not built yet (honest status)
- an LLM relevance judge ("does this test really exercise this AC?") calibrated against human labels
- trust scores learned from sample results and production escapes
- one shared ID spine across stories, tests and releases
