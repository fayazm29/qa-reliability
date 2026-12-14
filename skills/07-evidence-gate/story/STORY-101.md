# STORY-101: Submit an expense claim

As an employee, I want to submit an expense claim, so that I get paid back for work costs.

| ID | Acceptance criterion | Type | Evidence the team agreed |
|---|---|---|---|
| AC-1 | A claim over £500 needs manager approval | business rule | unit + API + Karate |
| AC-2 | A claim of exactly £500 is approved automatically | edge | unit + Playwright |
| AC-3 | A zero or negative amount is rejected with 422 | negative | API + Karate |
| AC-4 | The claim response keeps the shape the web app relies on | contract | Pact consumer + provider verification |
| AC-5 | A user can submit a claim from the form and see its status | journey | Playwright |

Risk: **high**. Money is paid out, so AC-1 is tier **critical** in `evidence/sampling.yml`.
