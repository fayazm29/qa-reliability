"""Evidence Sentinel v0: QA verifies evidence instead of re-testing.

Reads the dev's claim (evidence/STORY-*.yml), the CI results (JUnit XML from pytest and Karate,
the Pact file, Playwright traces) and the run stamp (reports/run.json). For every acceptance
criterion it checks that the evidence is:
  1. present      - at least one evidence item listed
  2. from CI      - the referenced test actually ran in this pipeline (not a screenshot or a local run)
  3. passing      - passed, not failed, not skipped
  4. real         - the test asserts something (an empty test that "passes" proves nothing)
  5. fresh        - the run is stamped with the commit being reviewed
Then it applies the risk-based sampling policy to pick what QA re-checks by hand,
writes reports/evidence-card.md (posted as the PR comment) and exits non-zero if evidence is missing.

Usage: python sentinel/evidence_sentinel.py evidence/STORY-101.yml
"""
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def load_results():
    """All JUnit testcases from every suite, keyed by (classname, base test name)."""
    results = {}
    for xml in list(REPORTS.glob("*.xml")) + list(REPORTS.rglob("karate-reports/*.xml")):
        for tc in ET.parse(xml).iter("testcase"):
            base = re.sub(r"\[.*\]$", "", tc.get("name"))
            tags = {c.tag for c in tc}
            state = "failed" if tags & {"failure", "error"} else "skipped" if "skipped" in tags else "passed"
            key = (tc.get("classname"), base)
            prev = results.get(key)
            # a parametrised test passes only if every case passed
            if prev is None or (prev == "passed" and state != "passed") or (prev == "skipped" and state == "failed"):
                results[key] = state
    return results


def resolve(ref: str):
    """Map a manifest ref to (classname, test name, source file)."""
    if "::" not in ref:
        return None
    path, name = ref.split("::", 1)
    if path.endswith(".feature"):
        return "tests.karate." + Path(path).stem, name, ROOT / "tests" / "karate" / path
    return path[:-3].replace("/", "."), name, ROOT / path


def asserts_something(src: Path, name: str) -> bool:
    if src.suffix == ".feature":
        block = src.read_text().split(f"Scenario: {name}", 1)
        if len(block) < 2:
            return False
        body = block[1].split("Scenario:", 1)[0]
        return bool(re.search(r"^\s*(Then status|And match|\* match|Then match)", body, re.M))
    tree = ast.parse(src.read_text())
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name == name:
            for node in ast.walk(fn):
                if isinstance(node, ast.Assert):
                    return True
                if isinstance(node, ast.Call):
                    f = node.func
                    called = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
                    if called in {"expect", "raises", "verify"} or called.startswith("to_"):
                        return True
    return False


def current_sha() -> str:
    if os.environ.get("EVIDENCE_SHA"):  # the PR head commit (GITHUB_SHA is the merge commit on PRs)
        return os.environ["EVIDENCE_SHA"]
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "local"


def check_item(item, results):
    ref = item.get("ref", "")
    r = resolve(ref)
    if r is None:
        return False, "not CI evidence (no test reference)"
    cls, name, src = r
    state = results.get((cls, name))
    if state is None:
        return False, "did not run in CI"
    if state != "passed":
        return False, state
    if not src.exists() or not asserts_something(src, name):
        return False, "runs but asserts nothing"
    return True, "ok"


def sample(crit, quality, policy, sha):
    tier = crit.get("tier", "medium")
    p = policy["tiers"][tier] * policy["evidence_factor"][quality] * policy["trust_factor"][policy.get("area_trust", "normal")]
    p = 1.0 if tier == "critical" else max(policy["floor"], min(1.0, p))
    draw = int(hashlib.sha256(f"{sha}:{crit['id']}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    chosen = tier == "critical" or draw < p
    why = "always (critical)" if tier == "critical" else f"p={p:.2f}, draw={draw:.2f}"
    return chosen, why, policy["recheck_depth"][tier]


def main(manifest_path):
    manifest = yaml.safe_load(Path(manifest_path).read_text())
    policy = yaml.safe_load((ROOT / "evidence" / "sampling.yml").read_text())
    results = load_results()
    run = json.loads((REPORTS / "run.json").read_text()) if (REPORTS / "run.json").exists() else {}
    sha = current_sha()
    fresh = run.get("sha") == sha
    rows, samples, sampled_ids, ok_all = [], [], [], fresh
    for crit in manifest["criteria"]:
        items = crit.get("evidence") or []
        checks = [(it, *check_item(it, results)) for it in items]
        good = [c for c in checks if c[1]]
        problems = [f"{c[0].get('kind')}: {c[2]}" for c in checks if not c[1]]
        if not items:
            verdict, note = "FAIL", "no evidence listed"
        elif problems:
            verdict, note = "FAIL", "; ".join(problems)
        else:
            verdict, note = "PASS", ""
        ok_all &= verdict == "PASS"
        kinds = sorted({c[0]["kind"] for c in good})
        quality = "strong" if len(kinds) >= 2 else "amber"
        chosen, why, depth = sample(crit, quality, policy, sha)
        if chosen:
            sampled_ids.append(crit["id"])
            samples.append(f"- **{crit['id']}** ({crit.get('tier')}, {why}): {depth}")
        rows.append(f"| {crit['id']} | {crit.get('tier')} | {', '.join(kinds) or '-'} | {len(good)}/{len(items)} | {quality} | {verdict}{' - ' + note if note else ''} |")

    title = "EVIDENCE COMPLETE - ready for QA audit" if ok_all else "MORE EVIDENCE NEEDED"
    card = [
        f"## Evidence card · {manifest['story']} @ `{sha[:7]}` · {title}",
        "",
        f"Run: {'this commit' if fresh else 'STALE - results are not from this commit'} · CI: {run.get('ci', 'unknown')} · run id: {run.get('run_id', '-')}",
        "",
        "| AC | Tier | Evidence kinds | Valid items | Quality | Verdict |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
        "### QA sample (re-check these; trust the rest of the evidence)",
        *(samples or ["- none drawn this run (floor still applies on the next commit)"]),
        "",
        "QA decision (as a PR review comment): `/evidence accept "
        + " ".join(f"{a}:ok" for a in sampled_ids)
        + "` (mark any that didn't hold as `:fail`) or `/evidence reject <reason>`.",
    ]
    (REPORTS / "evidence-card.md").write_text("\n".join(card) + "\n")
    print("\n".join(card))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "evidence" / "STORY-101.yml"))
