"""Turn this run's JUnit and Broker evidence into a portable release report."""

import json
import os
from dataclasses import asdict
from html import escape
from pathlib import Path
from xml.etree import ElementTree

from contract_framework.broker import release_plan, release_versions

REPORTS = Path("reports")
STAGES = {
    "unit": "Gate and handler unit tests",
    "consumer-contract": "Consumer contracts",
    "provider-api": "FastAPI smoke tests",
    "provider-contract": "Provider and compatibility tests",
    "broker": "Pact Broker verification",
    "kafka": "Kafka round trip",
}


def evidence(name: str) -> dict:
    path = REPORTS / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def stage(name: str, label: str) -> tuple[int, int, str]:
    path = REPORTS / f"{name}.xml"
    if not path.exists():
        return 0, 0, f"<tr><td>{label}</td><td colspan='3'>Missing results</td></tr>"
    suite = ElementTree.parse(path)
    properties = {p.get("name"): p.get("value") for p in suite.findall(".//properties/property")}
    if not release_versions().items() <= properties.items():
        return 0, 0, f"<tr><td>{label}</td><td colspan='3'>Different build</td></tr>"
    cases = suite.findall(".//testcase")
    passed = sum(not any(c.tag in {"failure", "error", "skipped"} for c in case) for case in cases)
    duration = sum(float(case.get("time", "0")) for case in cases)
    status = "Passed" if passed and passed == len(cases) else "Blocked" if cases else "Missing"
    details = "".join(f"<li>{escape(case.attrib['name'])}</li>" for case in cases)
    row = (
        f"<tr><td><details><summary>{label}</summary><ul>{details}</ul></details></td>"
        f"<td>{passed} / {len(cases)}</td><td>{duration:.2f}s</td><td>{status}</td></tr>"
    )
    return passed, len(cases), row


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    stages = [stage(name, label) for name, label in STAGES.items()]
    passed = sum(s[0] for s in stages)
    total = sum(s[1] for s in stages)
    matrix = evidence("can-i-deploy")
    control = evidence("negative-control")
    checks = matrix.get("checks", [])
    verified = sum(row["status"] == "verified" for row in checks)
    expected = [{**asdict(pair), "status": "verified"} for pair in release_plan()]
    current = release_versions()
    ready = (
        all(n == p and p > 0 for p, n, _ in stages)
        and matrix.get("deployable") is True
        and matrix.get("versions") == current
        and checks == expected
        and control.get("version") == current["provider"] + "-missing-email"
        and control.get("status") == "incompatible"
    )
    verdict = "Compatible" if ready else "Blocked"
    build = escape(current["build"])
    note = (
        "The final row checks the archived v1 account client against the candidate provider."
        if ready
        else "Review failed, missing or stale evidence before releasing this build."
    )
    rows = "".join(
        f"<tr><td>{escape(r['consumer'])}<code>{escape(r['consumer_version'])}</code></td>"
        f"<td>{escape(r['provider'])}<code>{escape(r['provider_version'])}</code></td>"
        f"<td>{escape(r['status'])}</td></tr>"
        for r in checks
    )
    reason = escape(control.get("reason", "No negative control result recorded"))
    status = escape(control.get("status", "unknown"))
    color = "#096650" if ready else "#9f321b"
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Contract verification · {verdict}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#eef2f6;color:#172a40;
font:16px/1.5 system-ui,sans-serif}}main{{max-width:1080px;margin:auto;padding:3vw}}
header,section{{padding:clamp(16px,3vw,32px);margin:16px 0;border-radius:14px;background:white}}
header{{background:#13263b;color:white}}small{{letter-spacing:.12em;color:#98e6d5}}
h1{{font-size:clamp(24px,4vw,40px);margin:12px 0}}h2{{font-size:21px;margin:0 0 12px}}
code{{display:block;font-size:12px;opacity:.8;overflow-wrap:anywhere}}
table{{width:100%;border-collapse:collapse;text-align:left;font-size:14px}}
th,td{{padding:12px 6px;border-bottom:1px solid #dce3eb;vertical-align:top}}
td:last-child{{font-weight:650;text-transform:capitalize}}
th{{color:#546579}}summary{{cursor:pointer}}summary:hover{{text-decoration:underline}}
ul{{font:12px/1.7 monospace;padding-left:15px;overflow-wrap:anywhere}}
b{{background:{color};color:white;padding:5px 12px;border-radius:6px}}
@media(max-width:600px){{table{{font-size:12px;table-layout:fixed}}td,th{{overflow-wrap:anywhere}}
th:first-child{{width:40%}}code{{font-size:10px}}}}
</style></head><body><main>
<header><small>PACT V4 / RELEASE EVIDENCE</small><h1>Contract verification</h1>
<p><b>{verdict}</b> &nbsp; {passed} of {total} tests passed · {verified} version pairs verified</p>
<code>Build {build}</code></header>
<section><h2>Deployment compatibility</h2>
<table><thead><tr><th>Consumer</th><th>Provider</th><th>Decision</th></tr></thead>
<tbody>{rows}</tbody></table>
<p>{note}</p>
</section><section><h2>Breaking change control</h2>
<p>The Broker marked the provider missing <em>email</em> as <strong>{status}</strong>.</p>
<code>{reason}</code></section>
<section><h2>Test results</h2><p>Expand a stage to see the checks it ran.</p>
<table><thead><tr><th>Stage</th><th>Passed</th><th>Time</th><th>Result</th></tr></thead>
<tbody>{"".join(s[2] for s in stages)}</tbody></table></section>
</main></body></html>"""
    (REPORTS / "contract-quality-report.html").write_text(html, encoding="utf-8")
    summary = (
        f"## Contract verification · {verdict}\n\n"
        f"{passed}/{total} tests passed · {verified} version pairs verified · "
        f"Breaking change marked {status}\n\n"
        "Open `reports/contract-quality-report.html` in the workflow artifact for details.\n"
    )
    print(summary)
    if output := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(output).open("a", encoding="utf-8") as file:
            file.write(summary)
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
