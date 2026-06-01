"""
Run the AI eval harness against two model snapshots:

    python run_eval.py golden       # the known-good model: everything PASSes
    python run_eval.py regressed    # a degraded model: the harness FAILs the bad case
                                    # but does NOT fail on harmless rephrasing

This is the whole point of the skill: prove the harness is sensitive to real
degradation and tolerant of acceptable variation.
"""

import sys
from pathlib import Path

from eval_harness import (
    EvalCase, EvalSuite, FakeSeededLLM, Verdict, load_fixtures,
    confidence_within, exact_field, must_contain_action, semantic_similarity,
)

HERE = Path(__file__).parent
GOLDEN = load_fixtures(HERE / "fixtures_golden.json")


def build_suite(model_outputs: dict) -> EvalSuite:
    """The expected values come from the golden run; the actual values come from
    whichever model snapshot we're testing."""
    suite = EvalSuite(FakeSeededLLM(model_outputs))

    suite.add_case(EvalCase(
        conversation_id="conv_billing_dispute_001",
        expected=GOLDEN["conv_billing_dispute_001"],
        checks=[
            exact_field("intent"),
            confidence_within("confidence", tolerance=0.05),
            semantic_similarity("summary", min_pass=0.55, min_warn=0.40),
            must_contain_action({"flag_billing", "book_callback"}),
        ],
    ))
    suite.add_case(EvalCase(
        conversation_id="conv_new_lead_002",
        expected=GOLDEN["conv_new_lead_002"],
        checks=[
            exact_field("intent"),
            confidence_within("confidence", tolerance=0.05),
            semantic_similarity("summary", min_pass=0.55, min_warn=0.40),
            must_contain_action({"create_lead", "book_callback"}),
        ],
    ))
    suite.add_case(EvalCase(
        conversation_id="conv_cancellation_003",
        expected=GOLDEN["conv_cancellation_003"],
        checks=[
            exact_field("intent"),
            confidence_within("confidence", tolerance=0.05),
            semantic_similarity("summary", min_pass=0.55, min_warn=0.40),
            must_contain_action({"flag_retention", "book_callback"}),
        ],
    ))
    return suite


def main(snapshot: str) -> int:
    fixtures = {"golden": "fixtures_golden.json", "regressed": "fixtures_regressed.json"}
    outputs = load_fixtures(HERE / fixtures[snapshot])
    results = build_suite(outputs).run()

    print(f"\n=== AI Eval Report :: model snapshot = '{snapshot}' ===\n")
    for r in results:
        marker = {"PASS": "✓", "WARN": "~", "FAIL": "✗"}[r.verdict.value]
        print(f"[{marker}] {r.conversation_id}  →  {r.verdict.value}")
        for c in r.checks:
            if c.verdict is not Verdict.PASS:
                print(f"      └─ {c.name}: {c.verdict.value}  ({c.detail})")

    summary = EvalSuite.summarise(results)
    print(f"\n  total={summary['total']}  pass={summary['passed']}  "
          f"warn={summary['warned']}  fail={summary['failed']}")
    print(f"  SUITE VERDICT: {summary['suite_verdict'].value}\n")

    # A FAIL verdict returns a non-zero exit code → blocks the CI quality gate.
    return 1 if summary["suite_verdict"] is Verdict.FAIL else 0


if __name__ == "__main__":
    snap = sys.argv[1] if len(sys.argv) > 1 else "golden"
    sys.exit(main(snap))
