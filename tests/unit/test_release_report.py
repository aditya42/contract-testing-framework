"""Exercise the report against a complete release and a stale stage."""

import json
import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest

from contract_framework import broker


def test_reject_mixed_builds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = Path(__file__).resolve().parents[2] / "scripts/report.py"
    report = runpy.run_path(str(script))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setenv("BUILD_VERSION", "current")
    monkeypatch.setenv("CONSUMER_VERSION", "client-2")
    monkeypatch.setenv("PROVIDER_VERSION", "service-7")
    monkeypatch.setattr(broker, "check_pair", Mock(return_value="verified"))
    assert broker.main() == 0
    directory = tmp_path / "reports"
    (directory / "negative-control.json").write_text(
        json.dumps({"version": "service-7-missing-email", "status": "incompatible"})
    )
    properties = "".join(
        f'<property name="{key}" value="{value}"/>'
        for key, value in broker.release_versions().items()
    )
    xml = (
        f"<testsuite><properties>{properties}</properties>"
        '<testcase name="example" time="1"/></testsuite>'
    )
    for stage in report["STAGES"]:
        (directory / f"{stage}.xml").write_text(xml)
    assert report["main"]() == 0

    (directory / "kafka.xml").write_text(xml.replace("current", "older"))
    assert report["main"]() == 1
    assert "Different build" in (directory / "contract-quality-report.html").read_text()
    (directory / "kafka.xml").write_text(xml)
    monkeypatch.setenv("PROVIDER_VERSION", "service-8")
    assert report["main"]() == 1
