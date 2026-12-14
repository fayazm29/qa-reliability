"""Post Evidence Gate results to the Jira story named in the PR title or branch.

Skips quietly unless JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN are set
(GitHub secrets). Never prints the token.
Env: PR_TITLE, PR_BRANCH, PR_URL, EVENT (card|signoff|plan), MESSAGE.
"""
import base64, json, os, re, sys, urllib.request

base, email, token = (os.environ.get(k, "") for k in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"))
if not (base and email and token):
    print("Jira not configured; skipping.")
    sys.exit(0)

text = f"{os.environ.get('PR_TITLE','')} {os.environ.get('PR_BRANCH','')}"
m = re.search(r"\b([A-Z][A-Z0-9]+-\d+)\b", text)
if not m:
    print("No Jira key in PR title or branch; skipping.")
    sys.exit(0)
key = m.group(1)

icons = {"card": "🤖 Evidence card", "plan": "📋 Evidence plan", "signoff": "✅ QA sign-off"}
event = os.environ.get("EVENT", "card")
msg = os.environ.get("MESSAGE", "").strip()
body = f"{icons.get(event, 'Evidence Gate')}: {msg}\nPR: {os.environ.get('PR_URL','')}"

auth = base64.b64encode(f"{email}:{token}".encode()).decode()
req = urllib.request.Request(
    f"{base.rstrip('/')}/rest/api/2/issue/{key}/comment",
    data=json.dumps({"body": body}).encode(),
    headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=20) as r:
        print(f"Posted to {key}: HTTP {r.status}")
except urllib.error.HTTPError as e:
    print(f"Jira said {e.code} for {key}; not failing the gate.")
