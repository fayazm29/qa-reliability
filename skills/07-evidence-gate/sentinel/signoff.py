"""QA sign-off: turns `/evidence accept ...` or `/evidence reject ...` into a commit status.

Inputs (env): COMMAND (the comment text), ACTOR (who wrote it), PR_AUTHOR, HEAD_SHA,
              CARD (the latest evidence card body posted on the PR).
Output: writes signoff.json  {state, description, comment}  for the workflow to apply.

Commands:
  /evidence plan-ok                 QA approves the evidence PLAN (criteria, examples, mutants) early, before the code is done
  /evidence accept AC-1:ok ...      QA signs off the evidence after re-checking the sample
  /evidence reject <reason>         QA sends it back

Rules:
  - accept needs an approved plan whose hash matches the current plan (a changed plan needs re-approval)
  - only people in evidence/signoff-policy.yml approvers may sign off
  - the PR author may not sign off their own PR (unless allow_self_signoff, for solo repos)
  - accept needs an evidence card for THIS commit that says EVIDENCE COMPLETE
  - accept must give a result for every criterion QA was asked to sample (AC-1:ok ...)
  - any sampled criterion marked :fail turns the accept into a reject (and is logged for trust scores)
  - a new push resets the sign-off to pending (handled in evidence-gate.yml)
"""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
policy = yaml.safe_load((ROOT / "evidence" / "signoff-policy.yml").read_text())

cmd = os.environ["COMMAND"].strip()
actor, author, sha = os.environ["ACTOR"], os.environ["PR_AUTHOR"], os.environ["HEAD_SHA"]
card = os.environ.get("CARD", "")
plan_hash = os.environ.get("PLAN_HASH", "")
plan_ok_for_current = bool(plan_hash) and f"plan `{plan_hash}`" in os.environ.get("PLAN_APPROVALS", "")
now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def out(state, description, comment, context="evidence-signoff"):
    Path("signoff.json").write_text(json.dumps({"state": state, "description": description[:140], "comment": comment, "context": context}))
    print(state, "-", description)


m = re.match(r"/evidence\s+(accept|reject|plan-ok)\b(.*)", cmd, re.S | re.I)
if not m:
    out("ignore", "not an /evidence command", "")
    raise SystemExit(0)
verb, rest = m.group(1).lower(), m.group(2).strip()

if actor not in policy["approvers"]:
    out("ignore", f"@{actor} is not a QA approver", f"⛔ @{actor} isn't on the QA approvers list (`evidence/signoff-policy.yml`). Sign-off not recorded.")
    raise SystemExit(0)
if actor == author and not policy.get("allow_self_signoff", False):
    out("ignore", "authors cannot sign off their own PR", f"⛔ @{actor}, you opened this PR, so you can't sign off its evidence. Ask another QA approver.")
    raise SystemExit(0)

card_for_this_commit = f"@ `{sha[:7]}`" in card
complete = "EVIDENCE COMPLETE" in card and card_for_this_commit
sampled = re.findall(r"^- \*\*(AC-\d+)\*\*", card, re.M) if card_for_this_commit else []

if verb == "plan-ok":
    out("success", f"Plan approved by {actor}", 
        f"### 📋 Evidence plan approved by @{actor}\n- plan `{plan_hash}` · commit `{sha[:7]}` · {now}\n\n"
        f"QA agrees these criteria, examples and bug checks are the right proof. If the plan changes, it needs approving again.",
        context="evidence-plan")
    raise SystemExit(0)

if verb == "reject":
    reason = rest or "no reason given"
    out("failure", f"Rejected by {actor}: {reason}",
        f"### ❌ Evidence rejected by @{actor}\n"
        f"- Commit: `{sha[:7]}` · {now}\n- Reason: {reason}\n\n"
        f"@{author} please add the missing evidence and push. A new commit resets the sign-off for QA to verify again.")
    raise SystemExit(0)

# accept
if not plan_ok_for_current:
    out("failure", "Accept refused: the evidence plan is not approved",
        f"### ⛔ Accept refused\nThe evidence plan (plan `{plan_hash}`) hasn't been approved, or it changed since it was approved. "
        f"QA first comments `/evidence plan-ok`, ideally on the draft PR before the code is written.")
    raise SystemExit(0)
if not complete:
    why = "the evidence card for this commit is not complete" if card_for_this_commit else "there is no evidence card for this commit yet"
    out("failure", f"Accept refused: {why}",
        f"### ⛔ Accept refused\n{why.capitalize()} (commit `{sha[:7]}`). QA can only accept complete evidence. Wait for the `evidence-gate` check, then try again.")
    raise SystemExit(0)

results = dict(re.findall(r"(AC-\d+)\s*:\s*(ok|fail)", rest, re.I))
missing = [ac for ac in sampled if ac not in results]
if missing:
    out("failure", f"Accept refused: no result for sampled {', '.join(missing)}",
        f"### ⛔ Accept refused\nThe card asked QA to re-check {', '.join(sampled)}. No result given for **{', '.join(missing)}**.\n"
        f"Use: `/evidence accept {' '.join(a + ':ok' for a in sampled)}` (or `:fail` for any that didn't hold).")
    raise SystemExit(0)

failed = [ac for ac, r in results.items() if r.lower() == "fail"]
if failed:
    out("failure", f"Sampled re-check failed: {', '.join(failed)}",
        f"### ❌ Sampled re-check failed: {', '.join(failed)}\n"
        f"@{actor} re-checked the sample and the evidence did not hold for {', '.join(failed)}, so this is a reject even though it said accept.\n"
        f"Trust for this area drops, so its sampling rate rises next time. @{author} please fix and push.")
    raise SystemExit(0)

lines = "\n".join(f"| {ac} | ok |" for ac in sampled) or "| none sampled | - |"
out("success", f"Signed off by {actor} ({len(sampled)} sampled, all held)",
    f"### ✅ Evidence signed off by @{actor}\n"
    f"- Commit: `{sha[:7]}` · {now}\n- Evidence card: complete\n\n"
    f"| Sampled criterion | QA re-check |\n|---|---|\n{lines}\n\n"
    f"This comment is the audit record. A new push resets the sign-off.")
