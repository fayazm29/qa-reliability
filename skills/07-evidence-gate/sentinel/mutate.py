"""Mutation check: break each rule in a temporary copy of the service, re-run the evidence, record what went red.
Writes reports/mutations.json. QA reads the result in plain English on the evidence card."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
KARATE = os.environ.get("KARATE_JAR", str(ROOT / "karate.jar"))


def failed_refs_pytest(xml):
    out = set()
    for tc in ET.parse(xml).iter("testcase"):
        if any(c.tag in ("failure", "error") for c in tc):
            path = tc.get("classname").replace(".", "/") + ".py"
            out.add(f"{path}::{tc.get('name').split('[')[0]}")
    return out


def failed_refs_karate(folder):
    out = set()
    for xml in Path(folder).rglob("*.xml"):
        for tc in ET.parse(xml).iter("testcase"):
            if any(c.tag in ("failure", "error") for c in tc):
                out.add(f"claims.feature::{tc.get('name')}")
    return out


def run_mutant(m, port):
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "service", tmp / "service")
    src = tmp / "service" / m["file"]
    text = src.read_text()
    assert m["find"] in text, f"mutant {m['id']}: pattern not found"
    src.write_text(text.replace(m["find"], m["replace"], 1))
    env = {**os.environ, "SERVICE_DIR": str(tmp / "service"), "PORT": str(port)}
    xml = tmp / "pytest.xml"
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={xml}",
                    "tests/unit", "tests/api", "tests/e2e", "tests/contract/test_claims_pact.py::test_provider_honours_pact"],
                   cwd=ROOT, env=env, capture_output=True)
    failed = failed_refs_pytest(xml)
    if Path(KARATE).exists():
        srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--port", str(port + 1), "--log-level", "warning"],
                               cwd=tmp / "service")
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", port + 1), timeout=0.2).close(); break
            except OSError:
                time.sleep(0.1)
        subprocess.run(["java", f"-Dbase.url=http://127.0.0.1:{port + 1}", "-jar", KARATE, "tests/karate",
                        "-o", str(tmp / "karate"), "-f", "~html,junit:xml"], cwd=ROOT, capture_output=True)
        srv.terminate()
        failed |= failed_refs_karate(tmp / "karate")
    shutil.rmtree(tmp, ignore_errors=True)
    return sorted(failed)


def main():
    mutants = yaml.safe_load((ROOT / "evidence" / "mutations.yml").read_text())
    results = []
    for i, m in enumerate(mutants):
        caught = run_mutant(m, 8800 + 10 * i)
        results.append({**m, "caught_by": caught})
        print(f"{m['id']} {m['describe']}: caught by {len(caught)} -> {caught}")
    (REPORTS / "mutations.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
