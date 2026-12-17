"""The registration publisher's wire format, shared by Pact and the Kafka adapter."""

import json
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    key: bytes
    value: bytes
    headers: dict[str, str]


def registration_event(user: Mapping[str, object]) -> Event:
    payload = {
        "schemaVersion": 1,
        "userId": user["id"],
        "email": user["email"],
        "createdOn": user["created_on"],
    }
    return Event(
        key=str(user["id"]).encode(),
        value=json.dumps(payload).encode(),
        headers={"contentType": "application/json", "eventType": "user.registered"},
    )
