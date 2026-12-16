# EG-1 · Claims over £500 need manager approval
Branch EG-1-close-gaps (no PR yet) · commit c1bf7f5 + uncommitted changes · Risk: critical (AC-1) · Status: LOCAL, not valid for sign-off

> Local run on 2026-12-15: `pytest tests/e2e tests/contract tests/unit tests/api` → 14 passed, 1 skipped (the existing `test_negative_amount_todo`). Playwright ran on the installed Chrome (`PW_CHANNEL=chrome`). Karate and the mutation check were **not run** (no `karate.jar`). Tests are tagged `STORY-101`, not `EG-1`.

## Acceptance criteria → evidence
| AC | What it means | QA examples | Test types | Tests | Result |
|---|---|---|---|---|---|
| AC-1 | A claim over £500 goes to a manager for approval | 500.01 ✔ unit · 501 ✖ karate only, not run · 750 ✔ api | unit, api, karate | test_rules.py::test_over_limit_needs_approval ✅ · test_claims_api.py::test_over_limit_claim_needs_approval ✅ · claims.feature::over 500 needs approval — | ⚠️ |
| AC-2 | A claim of exactly £500 is approved straight away | 500 ✔ unit, e2e, contract | unit, e2e | test_rules.py::test_exactly_limit_is_approved ✅ · test_claim_form.py::test_exactly_500_shows_approved ✅ | ✅ |
| AC-3 | A £0 or negative claim is refused (error 422) | 0 ✔ api, contract, e2e · -10 ✔ api | api, karate, unit (supporting) | test_claims_api.py::test_non_positive_amount_rejected[0,-10] ✅ · test_rules.py::test_non_positive_raises ✅ · claims.feature::zero amount is rejected — | ✅ |
| AC-4 | The reply keeps the shape the web app relies on | 600 → 201 needs_approval · 500 → 201 approved · 0 → 422 detail | contract | test_claims_pact.py::test_consumer_expects_claim_shape ✅ · test_claims_pact.py::test_consumer_expects_exactly_500_approved_shape ✅ · test_claims_pact.py::test_consumer_expects_zero_rejected_shape ✅ · test_claims_pact.py::test_provider_honours_pact ✅ | ✅ |
| AC-5 | The claim form shows the right message | 650 "Sent for manager approval" · 500 "Approved" · 0 "Rejected: amount must be positive" | e2e | test_claim_form.py::test_over_limit_shows_sent_for_approval ✅ · test_claim_form.py::test_exactly_500_shows_approved ✅ · test_claim_form.py::test_zero_shows_rejected_message ✅ | ⚠️ |

## Gaps
- AC-5: all three messages are now tested, but nothing ties the text to the wording Ops agreed. Attach the agreed text to the story and confirm it matches the tests.
- AC-1: example 501 is covered only by Karate, which was not run. Run Karate, or add 501 to the API test.
- Mutation check not run. `evidence/mutations.yml` has no mutant for AC-4 or AC-5. Add M4 (drop `detail` from the 422 body, or rename `status`) and M5 (change the rejected message text).
- AC-4 and AC-5 are each proved by one test type only, so the sentinel rates them "amber" quality.
- The provider test relies on running after the consumer tests in the same file. Running it alone or in random order verifies whatever pact file is already there.
- CI needs `playwright install` for the pinned browser, or `PW_CHANNEL=chrome`. Locally, Playwright 1.66's bundled browser was missing.
- Tracing: tag tests with `EG-1`, or map the key, so the gate finds them by story.
- These two tests still prove nothing and are not counted: `test_rules.py::test_over_limit_smoke` (no assertion) and `test_claims_api.py::test_negative_amount_todo` (skipped).

## Would the tests catch a bug?
Partly checked. The builder broke the written pact by hand (expected 400 instead of 422 for £0), and `test_provider_honours_pact` failed with "expected 400 but was 422". The mutation check for M1–M3 was not run.

## QA evidence to check (not automated)
- [ ] Exploratory, 20 min: amounts like 500.001, 1e3, "500.00", empty, text, very large numbers; double-click Submit; check the status message clears between submissions
- [ ] Watch the Playwright traces (reports/traces/test_zero_shows_rejected_message.zip and the other two) and confirm the message appears after the response arrives
- [ ] Accessibility: the status `<p role="status">` is announced by a screen reader, including the rejected message; the amount field has a label
- [ ] Compare the on-screen wording with the wording Ops agreed

## PO notes
- Approval message wording agreed with Ops (exact text not attached to the story; see gap above)
- Multi-currency is out of scope: amounts are treated as £ only

## Sign-off
QA: @ · Sampled: · Decision: · PO accepted: ☐
