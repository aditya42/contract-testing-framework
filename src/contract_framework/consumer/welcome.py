"""Message handler for the welcome email service."""

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, EmailStr, PositiveInt


class Registration(BaseModel):
    schemaVersion: Literal[1]
    userId: PositiveInt
    email: EmailStr


def read_registration(body: str | bytes | None, headers: Mapping[str, object]) -> Registration:
    if (
        headers.get("eventType") != "user.registered"
        or headers.get("contentType") != "application/json"
    ):
        raise ValueError("Expected a JSON user.registered event")
    if not body:
        raise ValueError("Missing registration body")
    return Registration.model_validate_json(body, strict=True)
