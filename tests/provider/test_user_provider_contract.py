"""Verify the current contracts and replay the original account client's pact."""

import json
from pathlib import Path

import pytest
from pact import Verifier

from contract_framework.verification import event_verifier, http_verifier, registration_message

ROOT = Path(__file__).resolve().parents[2]
PACTS = ROOT / "pacts"
BASELINE = ROOT / "contracts/v1/user-consumer-user-provider.json"

pytestmark = pytest.mark.provider_contract


@pytest.mark.parametrize("consumer", ["user-consumer", "directory-consumer"])
def test_http_provider(provider_url: str, consumer: str) -> None:
    http_verifier(provider_url).add_source(PACTS / f"{consumer}-user-provider.json").verify()


def test_event_provider() -> None:
    event_verifier().add_source(PACTS / "welcome-consumer-registration-events.json").verify()


def test_v1_consumer_still_works(provider_url: str) -> None:
    http_verifier(provider_url).add_source(BASELINE).verify()


def test_v1_detects_removed_email(broken_provider_url: str) -> None:
    verifier = http_verifier(broken_provider_url).add_source(BASELINE)
    with pytest.raises(RuntimeError):
        verifier.verify()
    [error] = verifier.results["errors"]
    [mismatch] = error["mismatch"]["mismatches"]
    assert mismatch["type"] == "BodyMismatch"
    assert "email" in mismatch["mismatch"]


def test_event_detects_changed_user_id_type() -> None:
    message = registration_message()
    payload = json.loads(message["contents"])
    payload["userId"] = str(payload["userId"])
    message["contents"] = json.dumps(payload).encode()
    verifier = (
        Verifier("registration-events", host="127.0.0.1")
        .message_handler({"a user registration": message})
        .add_source(PACTS / "welcome-consumer-registration-events.json")
    )
    with pytest.raises(RuntimeError):
        verifier.verify()
    [error] = verifier.results["errors"]
    [mismatch] = error["mismatch"]["mismatches"]
    assert mismatch["type"] == "BodyMismatch"
    assert mismatch["path"] == "$.userId"
