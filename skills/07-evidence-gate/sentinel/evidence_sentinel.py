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


def fmt_amount(a: str) -> str:
    return f"£{a}" if not a.startswith("-") else f"-£{a[1:]}"


def load_examples():
    """ref -> [(amount, outcome)] from the recorder (pytest layers) and the Karate scenarios."""
    ex = {}
    f = REPORTS / "examples.jsonl"
    if f.exists():
        for line in f.read_text().splitlines():
            d = json.loads(line)
            ex.setdefault(d["ref"], []).append((d["amount"], d["outcome"]))
    feat = ROOT / "tests" / "karate" / "claims.feature"
    for block in feat.read_text().split("Scenario: ")[1:]:
        name = block.splitlines()[0].strip()
        amt = re.search(r"amount:\s*(-?[\d.]+)", block)
        st = re.search(r"status:\s*'(\w+)'", block)
        code = re.search(r"Then status (\d+)", block)
        if amt:
            outcome = st.group(1) if st else ("rejected" if code and code.group(1) == "422" else "?")
            ex.setdefault(f"claims.feature::{name}", []).append((amt.group(1), outcome))
    return ex


def pact_summary():
    lines = []
    for pf in (REPORTS / "pacts").glob("*.json"):
        pact = json.loads(pf.read_text())
        for it in pact.get("interactions", []):
            req, res = it["request"], it["response"]
            rules = res.get("matchingRules", {}).get("body", {})
            body = res.get("body", {}).get("content", {})
            parts = []
            for k in body:
                r = rules.get(f"$.{k}", {}).get("matchers", [{}])[0]
                kind = {"integer": "a whole number", "type": f"any {type(body[k]).__name__.replace('str', 'text')}",
                        "regex": f"one of {r.get('regex', '').strip('^$()').replace('|', ' / ')}"}.get(r.get("match"), f"exactly {body[k]!r}")
                parts.append(f"`{k}` is {kind}")
            sent = req.get("body", {}).get("content", {})
            lines.append(f"When **{pact['consumer']['name']}** sends {req['method']} {req['path']} with {sent}, "
                         f"**{pact['provider']['name']}** must reply {res['status']} where " + ", ".join(parts) + ".")
    return lines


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
    examples = load_examples()
    mutants = json.loads((REPORTS / "mutations.json").read_text()) if (REPORTS / "mutations.json").exists() else []
    listed = {it["ref"]: it["kind"] for c in manifest["criteria"] for it in (c.get("evidence") or [])}

    def kind_of_ref(ref):
        if ref in listed:
            return listed[ref]
        layer = "karate" if ref.startswith("claims.feature") else ref.split("/")[1] if ref.startswith("tests/") else "other"
        return f"{layer} (not in plan)"
    run = json.loads((REPORTS / "run.json").read_text()) if (REPORTS / "run.json").exists() else {}
    sha = current_sha()
    fresh = run.get("sha") == sha
    rows, samples, sampled_ids, ok_all = [], [], [], fresh
    for crit in manifest["criteria"]:
        items = crit.get("evidence") or []
        checks = [(it, *check_item(it, results)) for it in items]
        good = [c for c in checks if c[1]]
        problems = [f"{c[0].get('kind')}: {c[2]}" for c in checks if not c[1]]
        exercised = {a for it, okk, _ in checks if okk for a, _ in examples.get(it["ref"], [])}
        missing_ex = [e for e in crit.get("examples", []) if e not in exercised]
        if missing_ex:
            problems.append("example " + ", ".join(fmt_amount(e) for e in missing_ex) + " never exercised")
        for m in mutants:
            if m["ac"] == crit["id"] and not set(m["caught_by"]) & {it["ref"] for it, okk, _ in checks if okk}:
                problems.append(f"would NOT catch: {m['describe']}")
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
    # plain-language sections: QA reads examples and outcomes, not code
    rows_ex = {}
    for ref, pairs in examples.items():
        for a, o in pairs:
            rows_ex.setdefault((a, o), set()).add(kind_of_ref(ref))
    ex_lines = [f"| {fmt_amount(a)} | {o.replace('_', ' ')} | {', '.join(sorted(k))} |"
                for (a, o), k in sorted(rows_ex.items(), key=lambda x: float(x[0][0]))]
    mut_lines = []
    for m in mutants:
        kinds = sorted({kind_of_ref(r) for r in m["caught_by"]})
        mut_lines.append(f"- If **{m['describe'].lower()}** ({m['ac']}): " +
                         (f"{len(m['caught_by'])} tests go red ({', '.join(kinds)}) ✅" if m["caught_by"] else "**nothing goes red** ⚠️"))
    plain = [
        "### What was actually tested (inputs and outcomes recorded in CI)",
        "| Claim amount | Outcome | Proven by |", "|---|---|---|", *ex_lines, "",
        "### Would the evidence catch a bug? (rules deliberately broken in a copy of the service)",
        *(mut_lines or ["- mutation check not run"]),
        "- Note: the contract test catches none of these, by design. Contracts prove the response **shape**, not the business rule.", "",
        "### Contract in plain English (generated from the Pact file)",
        *([f"- {l}" for l in pact_summary()] or ["- no pact file"]), "",
    ]
    card = [
        f"## Evidence card · {manifest['story']} @ `{sha[:7]}` · {title}",
        "",
        f"Run: {'this commit' if fresh else 'STALE - results are not from this commit'} · CI: {run.get('ci', 'unknown')} · run id: {run.get('run_id', '-')}",
        "",
        "| AC | Tier | Evidence kinds | Valid items | Quality | Verdict |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
        *plain,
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
