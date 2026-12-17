"""The staff directory consumes a smaller projection than the account client."""

import requests
from pydantic import BaseModel, ConfigDict


class DirectoryEntry(BaseModel):
    model_config = ConfigDict(strict=True)
    id: int
    name: str
    active: bool


def lookup(base_url: str, user_id: int) -> DirectoryEntry:
    response = requests.get(f"{base_url.rstrip('/')}/users/{user_id}", timeout=5)
    response.raise_for_status()
    return DirectoryEntry.model_validate(response.json())
