"""Publish to a disposable local Broker, then verify using its native Pact API."""

import json
import os
import time
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
import requests
from pact import Verifier

from contract_framework import broker
from contract_framework.broker import BROKER, V1, Pair, check_pair, release_plan
from contract_framework.verification import event_verifier, http_verifier

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.integration


def wait_for_broker() -> None:
    if urlsplit(BROKER).hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("Use the local test Broker for publishing and negative controls")
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            if requests.get(f"{BROKER}/diagnostic/status/heartbeat", timeout=2).status_code == 200:
                return
        except (requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(1)
    raise TimeoutError("Pact Broker did not become ready")


def publish(pair: Pair) -> None:
    is_baseline = pair.consumer == "user-consumer" and pair.consumer_version == V1
    directory = "contracts/v1" if is_baseline else "pacts"
    path = ROOT / directory / f"{pair.consumer}-{pair.provider}.json"
    pact = json.loads(path.read_text(encoding="utf-8"))
    assert pact["consumer"]["name"] == pair.consumer
    assert pact["provider"]["name"] == pair.provider
    assert pact["interactions"]
    base = f"{BROKER}/pacts/provider/{pair.provider}/consumer/{pair.consumer}"
    requests.put(
        f"{base}/version/{pair.consumer_version}", json=pact, timeout=15
    ).raise_for_status()
    # A per-version tag avoids racing the latest publication on a long-lived local Broker.
    version_url = f"{BROKER}/pacticipants/{pair.consumer}/versions/{pair.consumer_version}"
    requests.put(
        f"{version_url}/tags/build-{pair.consumer_version}", json={}, timeout=15
    ).raise_for_status()


def from_broker(verifier: Verifier, pair: Pair) -> Verifier:
    branch = os.getenv("GITHUB_HEAD_REF") or os.getenv("GITHUB_REF_NAME") or "local"
    return (
        verifier.set_publish_options(version=pair.provider_version, branch=branch)
        .broker_source(BROKER, selector=True, use_env=False)
        .consumer_version(consumer=pair.consumer, tag=f"build-{pair.consumer_version}", latest=True)
        .build()
    )


@pytest.fixture(scope="module")
def published() -> list[Pair]:
    wait_for_broker()
    pairs = release_plan()
    assert pairs[0].consumer_version != V1, "Reserve the baseline SHA for the original pact"
    for pair in pairs:
        publish(pair)
    return pairs


def test_verify_versions_from_broker(published: list[Pair], provider_url: str) -> None:
    for pair in published:
        verifier = (
            http_verifier(provider_url) if pair.provider == "user-provider" else event_verifier()
        )
        result = from_broker(verifier, pair).verify()
        interactions = result.results["interactionResults"]
        assert interactions and {i["consumer"] for i in interactions} == {pair.consumer}
        assert check_pair(pair) == "verified", pair


def test_broker_blocks_removing_email(published: list[Pair], broken_provider_url: str) -> None:
    original = next(pair for pair in published if pair.consumer_version == V1)
    broken = replace(original, provider_version=original.provider_version + "-missing-email")
    verifier = from_broker(http_verifier(broken_provider_url), broken)
    with pytest.raises(RuntimeError):
        verifier.verify()
    [error] = verifier.results["errors"]
    [mismatch] = error["mismatch"]["mismatches"]
    assert mismatch["type"] == "BodyMismatch"
    assert "email" in mismatch["mismatch"]
    assert check_pair(broken) == "incompatible"
    Path("reports").mkdir(exist_ok=True)
    Path("reports/negative-control.json").write_text(
        json.dumps(
            {
                "provider": broken.provider,
                "version": broken.provider_version,
                "status": "incompatible",
                "reason": mismatch["mismatch"],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def test_unverified_provider_blocks_release(
    published: list[Pair], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Keep this deliberately blocked decision separate from the candidate report.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PROVIDER_VERSION", f"unverified-{uuid4().hex}")
    assert broker.main() == 1
    result = json.loads(Path("reports/can-i-deploy.json").read_text(encoding="utf-8"))
    assert result["deployable"] is False
    assert len(result["checks"]) == len(published)
    assert all(check["status"] == "unknown" for check in result["checks"])
