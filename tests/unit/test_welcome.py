import json

import pytest

from contract_framework.consumer.welcome import read_registration

HEADERS = {"contentType": "application/json", "eventType": "user.registered"}
VALID = {"userId": 456, "email": "bob@example.com", "schemaVersion": 1}


@pytest.mark.parametrize(
    "change",
    [{"userId": "456"}, {"userId": 0}, {"email": "invalid"}, {"schemaVersion": 2}],
)
def test_invalid_registration_is_rejected(change: dict) -> None:
    with pytest.raises(ValueError):
        read_registration(json.dumps(VALID | change), HEADERS)


@pytest.mark.parametrize("change", [{"eventType": "user.deleted"}, {"contentType": "text/plain"}])
def test_unexpected_metadata_is_rejected(change: dict) -> None:
    with pytest.raises(ValueError, match="Expected"):
        read_registration(json.dumps(VALID), HEADERS | change)


def test_additive_event_is_accepted() -> None:
    event = read_registration(json.dumps(VALID | {"locale": "en"}), HEADERS)
    assert event.email == "bob@example.com"
