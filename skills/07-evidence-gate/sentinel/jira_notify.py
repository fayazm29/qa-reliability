"""Post Evidence Gate results to the Jira story named in the PR title or branch.

Skips quietly unless JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN are set
(GitHub secrets). Never prints the token.
Env: PR_TITLE, PR_BRANCH, PR_URL, EVENT (card|plan|signoff|merged), MESSAGE.
On merged it also moves the story to Done.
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

icons = {"card": "🤖 Evidence card", "plan": "📋 Evidence plan", "signoff": "✅ QA sign-off", "merged": "🚀 Merged"}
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
def call(r):
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, b""

code, _ = call(req)
print(f"Comment on {key}: HTTP {code}")

if event == "merged":
    # Move the story to Done: the PR merged, so every evidence check was green.
    h = {"Authorization": f"Basic {auth}", "Accept": "application/json", "Content-Type": "application/json"}
    url = f"{base.rstrip('/')}/rest/api/3/issue/{key}/transitions"
    code, raw = call(urllib.request.Request(url, headers=h))
    done = [t for t in json.loads(raw or b"{}").get("transitions", [])
            if t.get("to", {}).get("statusCategory", {}).get("key") == "done"]
    if done:
        code, _ = call(urllib.request.Request(url, data=json.dumps({"transition": {"id": done[0]["id"]}}).encode(), headers=h, method="POST"))
        print(f"Moved {key} to {done[0]['to']['name']}: HTTP {code}")
    else:
        print(f"No Done transition found for {key}.")
