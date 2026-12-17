"""A deployment must have affirmative evidence for every required pair."""

import json
from unittest.mock import Mock

import pytest
import requests

from contract_framework import broker

PAIR = broker.Pair("client", "c2", "service", "p7")


def reply() -> dict:
    return {
        "summary": {"deployable": True},
        "matrix": [
            {
                "consumer": {"name": "client", "version": {"number": "c2"}},
                "provider": {"name": "service", "version": {"number": "p7"}},
                "verificationResult": {"success": True},
            }
        ],
    }


def test_exact_versions_are_queried(monkeypatch: pytest.MonkeyPatch) -> None:
    get = Mock()
    get.return_value.json.return_value = reply()
    monkeypatch.setattr(requests, "get", get)
    assert broker.check_pair(PAIR) == "verified"
    assert get.call_args.kwargs["params"] == [
        ("q[][pacticipant]", "client"),
        ("q[][version]", "c2"),
        ("q[][pacticipant]", "service"),
        ("q[][version]", "p7"),
        ("latestby", "cvpv"),
    ]


@pytest.mark.parametrize(
    "override",
    [
        {"consumer": {"name": "other", "version": {"number": "c2"}}},
        {"consumer": {"name": "client", "version": {"number": "c1"}}},
        {"provider": {"name": "service", "version": {"number": "p6"}}},
        {"provider": {"name": "service", "version": None}},
        {"verificationResult": None},
        {"verificationResult": {"success": "yes"}},
        {"ignored": True},
    ],
)
def test_wrong_or_missing_evidence_cannot_pass(override: dict) -> None:
    data = reply()
    data["matrix"][0].update(override)
    assert broker.decision(PAIR, data) == "unknown"


@pytest.mark.parametrize("count", [0, 2])
def test_ambiguous_results_cannot_pass(count: int) -> None:
    data = reply()
    data["matrix"] *= count
    assert broker.decision(PAIR, data) == "unknown"


def test_requires_both_summary_and_verification() -> None:
    data = reply()
    data["summary"]["deployable"] = False
    assert broker.decision(PAIR, data) == "unknown"
    data["matrix"][0]["verificationResult"]["success"] = False
    assert broker.decision(PAIR, data) == "incompatible"


@pytest.mark.parametrize("version", ["", "a/b", "..", "a b"])
def test_invalid_versions_are_rejected(version: str) -> None:
    with pytest.raises(ValueError):
        broker.Pair("client", version, "service", "p7")


@pytest.mark.parametrize(
    "last,expected",
    [("verified", 0), ("incompatible", 1), ("unknown", 1), (requests.Timeout(), 1)],
)
def test_release_exit_code(monkeypatch: pytest.MonkeyPatch, tmp_path, last, expected: int) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSUMER_VERSION", "client-2")
    monkeypatch.setenv("PROVIDER_VERSION", "service-7")
    monkeypatch.setattr(broker, "check_pair", Mock(side_effect=["verified"] * 3 + [last]))
    assert broker.main() == expected
    data = json.loads((tmp_path / "reports/can-i-deploy.json").read_text())
    assert data["deployable"] is (expected == 0)
    assert {r["consumer_version"] for r in data["checks"]} == {"client-2", broker.V1}
    assert {r["provider_version"] for r in data["checks"]} == {"service-7"}
