"""
AI / Non-Deterministic Eval Harness
====================================

The problem (Narwhal Labs / DeepBlue OS):
    An AI agent classifies inbound conversations (Voice/SMS/Email/WhatsApp) and
    decides what to do next. The same input does NOT always produce a byte-identical
    output. Traditional `assert actual == expected` testing is useless here.

    So how do you write a regression test that FAILS when the classifier degrades
    but PASSES when the model just phrases something differently?

This module is the answer: a scoring-based eval harness that separates
"acceptable variation" from "actual regression" using graded assertions.

No external API keys required to run the demo — a seeded fake LLM is provided so
the harness is fully reproducible. Swap `FakeSeededLLM` for a real client in prod.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from enum import Enum
from pathlib import Path
from typing import Callable


# ---------------------------------------------------------------------------
# 1. Determinism: seed + record/replay so non-deterministic systems become testable
# ---------------------------------------------------------------------------

class FakeSeededLLM:
    """A deterministic stand-in for a real LLM classifier.

    In production you'd record real LLM responses into fixtures and replay them,
    OR call the live model with temperature=0 and a fixed seed. Either way the
    harness below doesn't care where the response came from — it only scores it.
    """

    def __init__(self, fixtures: dict[str, dict]):
        self._fixtures = fixtures

    def classify(self, conversation_id: str) -> dict:
        if conversation_id not in self._fixtures:
            raise KeyError(f"No recorded fixture for conversation '{conversation_id}'")
        # Returning a copy keeps tests isolated from one another.
        return json.loads(json.dumps(self._fixtures[conversation_id]))


# ---------------------------------------------------------------------------
# 2. Graded assertions: the core idea
# ---------------------------------------------------------------------------

class Verdict(str, Enum):
    PASS = "PASS"            # within acceptable variation
    WARN = "WARN"            # degraded but not broken — surfaces in trend data
    FAIL = "FAIL"            # regression — blocks the merge


@dataclass
class CheckResult:
    name: str
    verdict: Verdict
    score: float            # 0.0–1.0
    detail: str


@dataclass
class EvalResult:
    conversation_id: str
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def verdict(self) -> Verdict:
        if any(c.verdict is Verdict.FAIL for c in self.checks):
            return Verdict.FAIL
        if any(c.verdict is Verdict.WARN for c in self.checks):
            return Verdict.WARN
        return Verdict.PASS


def exact_field(field_name: str) -> Callable[[dict, dict], CheckResult]:
    """Some fields MUST be deterministic. 'intent' is a label, not prose —
    if it changes, that's a real regression, full stop."""
    def check(expected: dict, actual: dict) -> CheckResult:
        exp, act = expected.get(field_name), actual.get(field_name)
        ok = exp == act
        return CheckResult(
            name=f"exact:{field_name}",
            verdict=Verdict.PASS if ok else Verdict.FAIL,
            score=1.0 if ok else 0.0,
            detail=f"expected {exp!r}, got {act!r}",
        )
    return check


def confidence_within(field_name: str, tolerance: float) -> Callable[[dict, dict], CheckResult]:
    """Confidence scores drift slightly between model versions. A small drift is
    fine; a large drop means the model got less sure and needs a human look."""
    def check(expected: dict, actual: dict) -> CheckResult:
        exp, act = float(expected.get(field_name, 0)), float(actual.get(field_name, 0))
        delta = abs(exp - act)
        if delta <= tolerance:
            v, s = Verdict.PASS, 1.0
        elif delta <= tolerance * 2:
            v, s = Verdict.WARN, 0.5
        else:
            v, s = Verdict.FAIL, 0.0
        return CheckResult(
            name=f"confidence:{field_name}",
            verdict=v, score=s,
            detail=f"expected ~{exp:.2f}, got {act:.2f} (Δ{delta:.2f}, tol {tolerance})",
        )
    return check


def semantic_similarity(field_name: str, min_pass: float, min_warn: float) -> Callable[[dict, dict], CheckResult]:
    """The hard one. The agent's summary/response is free text — it will never
    match word-for-word. We score *meaning overlap* instead of identity.

    SequenceMatcher is used here so the demo has zero dependencies. In production
    you'd swap in embedding cosine similarity (e.g. via the classifier service)
    behind this exact same interface."""
    def check(expected: dict, actual: dict) -> CheckResult:
        exp = _normalise(str(expected.get(field_name, "")))
        act = _normalise(str(actual.get(field_name, "")))
        ratio = SequenceMatcher(None, exp, act).ratio()
        if ratio >= min_pass:
            v, s = Verdict.PASS, ratio
        elif ratio >= min_warn:
            v, s = Verdict.WARN, ratio
        else:
            v, s = Verdict.FAIL, ratio
        return CheckResult(
            name=f"semantic:{field_name}",
            verdict=v, score=round(ratio, 3),
            detail=f"similarity {ratio:.2f} (pass≥{min_pass}, warn≥{min_warn})",
        )
    return check


def must_contain_action(required_actions: set[str]) -> Callable[[dict, dict], CheckResult]:
    """Behavioural assertion: regardless of phrasing, the agent MUST decide to do
    these things (e.g. 'book_callback'). Missing a required action is a FAIL even
    if everything else looks great."""
    def check(expected: dict, actual: dict) -> CheckResult:
        actions = set(actual.get("actions", []))
        missing = required_actions - actions
        ok = not missing
        return CheckResult(
            name="actions:required",
            verdict=Verdict.PASS if ok else Verdict.FAIL,
            score=1.0 if ok else 0.0,
            detail="all required actions present" if ok else f"missing {sorted(missing)}",
        )
    return check


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().strip())


# ---------------------------------------------------------------------------
# 3. The runner
# ---------------------------------------------------------------------------

@dataclass
class EvalCase:
    conversation_id: str
    expected: dict
    checks: list[Callable[[dict, dict], CheckResult]]


class EvalSuite:
    def __init__(self, llm: FakeSeededLLM):
        self.llm = llm
        self.cases: list[EvalCase] = []

    def add_case(self, case: EvalCase) -> None:
        self.cases.append(case)

    def run(self) -> list[EvalResult]:
        results = []
        for case in self.cases:
            actual = self.llm.classify(case.conversation_id)
            result = EvalResult(conversation_id=case.conversation_id)
            for check in case.checks:
                result.checks.append(check(case.expected, actual))
            results.append(result)
        return results

    @staticmethod
    def summarise(results: list[EvalResult]) -> dict:
        counts = {v: 0 for v in Verdict}
        for r in results:
            counts[r.verdict] += 1
        return {
            "total": len(results),
            "passed": counts[Verdict.PASS],
            "warned": counts[Verdict.WARN],
            "failed": counts[Verdict.FAIL],
            "suite_verdict": Verdict.FAIL if counts[Verdict.FAIL] else (
                Verdict.WARN if counts[Verdict.WARN] else Verdict.PASS
            ),
        }


def load_fixtures(path: str | Path) -> dict[str, dict]:
    return json.loads(Path(path).read_text())
