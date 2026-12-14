#!/usr/bin/env bash
# Run every suite, stamp the run with the commit, then let the Evidence Sentinel judge the evidence.
#   ./run_all.sh            honest PR: evidence complete -> exit 0
#   WEAK=1 ./run_all.sh     rushed PR: smoke test, skipped test, missing contract, laptop screenshot -> exit 1
set -uo pipefail
cd "$(dirname "$0")"
rm -rf reports && mkdir -p reports
KARATE_JAR=${KARATE_JAR:-karate.jar}

# 1. unit, API, contract (Pact) and e2e (Playwright) via pytest -> JUnit XML + Pact file + traces
python -m pytest -q --junitxml=reports/pytest.xml || true

# 2. Karate API tests against a live server -> JUnit XML
(cd service && python -m uvicorn app:app --port 8765 --log-level warning) & SERVER=$!
sleep 2
java -jar "$KARATE_JAR" tests/karate -o reports/karate -f ~html,junit:xml >/dev/null || true
kill $SERVER

# 3. would the evidence catch a bug? break each rule in a copy of the service and re-run
python sentinel/mutate.py

# 4. stamp: which commit and pipeline produced this evidence
SHA=${EVIDENCE_SHA:-$(git rev-parse HEAD 2>/dev/null || echo local)}
printf '{"sha":"%s","ci":"%s","run_id":"%s"}\n' "$SHA" "${CI:-false}" "${GITHUB_RUN_ID:-local}" > reports/run.json

# 5. judge the evidence, not the code
MANIFEST=evidence/STORY-101.yml
[ "${WEAK:-0}" = "1" ] && MANIFEST=evidence/STORY-101.weak.yml
python sentinel/evidence_sentinel.py "$MANIFEST"
