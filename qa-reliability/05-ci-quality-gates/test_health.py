"""
Test health observability
==========================

The brief: "Surface test health as a shared engineering metric — flake rates,
coverage trends, and time-to-feedback should be visible, not guessed at."

This computes those three metrics from a history of CI runs (the kind you'd parse
out of JUnit XML across builds). Output is JSON that feeds a dashboard, plus a
plain-text summary for a PR comment.

A "flake" is defined precisely: a test that produced BOTH a pass and a fail on the
SAME commit (i.e. re-running changed the result). That's the only honest signal —
a test that fails on a broken commit isn't flaky, it's correct.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass


@dataclass
class RunOutcome:
    commit: str
    test_id: str
    passed: bool
    duration_s: float


def flake_rate(history: list[RunOutcome]) -> dict[str, float]:
    """Per-test flake rate = fraction of commits where the test was non-deterministic."""
    by_test_commit: dict[str, dict[str, set[bool]]] = defaultdict(lambda: defaultdict(set))
    for r in history:
        by_test_commit[r.test_id][r.commit].add(r.passed)

    rates = {}
    for test_id, commits in by_test_commit.items():
        flaky_commits = sum(1 for outcomes in commits.values() if len(outcomes) > 1)
        rates[test_id] = round(flaky_commits / len(commits), 3)
    return {t: r for t, r in rates.items() if r > 0}  # only surface actual flakes


def coverage_trend(coverage_by_build: list[tuple[str, float]]) -> dict:
    """Direction + delta of coverage over the recorded builds."""
    if len(coverage_by_build) < 2:
        return {"trend": "insufficient_data", "latest": coverage_by_build[-1][1] if coverage_by_build else None}
    first, last = coverage_by_build[0][1], coverage_by_build[-1][1]
    delta = round(last - first, 2)
    return {
        "trend": "up" if delta > 0 else "down" if delta < 0 else "flat",
        "delta_pct": delta,
        "latest": last,
        "regressed": delta < 0,
    }


def time_to_feedback(history: list[RunOutcome]) -> dict:
    """Wall-clock a developer waits for the suite — p50 and p95 of total run time."""
    by_commit: dict[str, float] = defaultdict(float)
    for r in history:
        by_commit[r.commit] += r.duration_s
    durations = sorted(by_commit.values())
    if not durations:
        return {}

    def pct(p: float) -> float:
        idx = min(int(p * len(durations)), len(durations) - 1)
        return round(durations[idx], 1)

    return {"p50_s": pct(0.50), "p95_s": pct(0.95), "slowest_s": round(durations[-1], 1)}


def build_report(history: list[RunOutcome], coverage: list[tuple[str, float]]) -> dict:
    flakes = flake_rate(history)
    return {
        "flaky_tests": flakes,
        "flaky_test_count": len(flakes),
        "coverage": coverage_trend(coverage),
        "time_to_feedback": time_to_feedback(history),
        # A single number leadership can track week over week.
        "health_score": _health_score(flakes, coverage_trend(coverage)),
    }


def _health_score(flakes: dict, cov: dict) -> int:
    """0–100. Starts at 100, docks for flakes and coverage regression."""
    score = 100
    score -= min(len(flakes) * 8, 50)          # each flaky test hurts, capped
    if cov.get("regressed"):
        score -= min(int(abs(cov.get("delta_pct", 0)) * 2), 30)
    return max(score, 0)


def format_summary(report: dict) -> str:
    cov = report["coverage"]
    ttf = report["time_to_feedback"]
    lines = [
        f"Test Health Score: {report['health_score']}/100",
        f"Flaky tests: {report['flaky_test_count']}",
        f"Coverage: {cov.get('latest')}% ({cov.get('trend')}, Δ{cov.get('delta_pct')}%)",
        f"Time-to-feedback: p50 {ttf.get('p50_s')}s / p95 {ttf.get('p95_s')}s",
    ]
    if report["flaky_tests"]:
        lines.append("Top offenders: " + ", ".join(
            f"{t} ({r:.0%})" for t, r in sorted(
                report["flaky_tests"].items(), key=lambda kv: -kv[1])[:3]))
    return "\n".join(lines)


if __name__ == "__main__":
    # Synthetic history: 3 commits, one genuinely flaky test, coverage slipping.
    history = [
        RunOutcome("c1", "test_login", True, 4.0),
        RunOutcome("c1", "test_billing", True, 6.0),
        RunOutcome("c1", "test_inbox_realtime", True, 5.0),
        RunOutcome("c1", "test_inbox_realtime", False, 5.0),   # flaked on c1
        RunOutcome("c2", "test_login", True, 4.2),
        RunOutcome("c2", "test_billing", True, 6.1),
        RunOutcome("c2", "test_inbox_realtime", True, 5.2),
        RunOutcome("c3", "test_login", True, 4.1),
        RunOutcome("c3", "test_billing", True, 5.9),
        RunOutcome("c3", "test_inbox_realtime", False, 5.1),
        RunOutcome("c3", "test_inbox_realtime", True, 5.3),    # flaked on c3
    ]
    coverage = [("c1", 84.0), ("c2", 83.1), ("c3", 81.7)]
    report = build_report(history, coverage)
    print(json.dumps(report, indent=2))
    print("\n--- PR comment ---")
    print(format_summary(report))
