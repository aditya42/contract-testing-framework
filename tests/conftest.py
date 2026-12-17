"""Bind the socket before starting Uvicorn so parallel processes cannot take its port."""

import os
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
import uvicorn
from fastapi import FastAPI

from contract_framework.provider.app import app, get_user

os.environ["PACT_DO_NOT_TRACK"] = "true"


@contextmanager
def serving(application: FastAPI) -> Iterator[str]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(application, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Provider failed to start")
                time.sleep(0.02)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=5)


@pytest.fixture(scope="session")
def provider_url() -> Iterator[str]:
    with serving(app) as url:
        yield url


@pytest.fixture(scope="session")
def broken_provider_url() -> Iterator[str]:
    """A test-only provider that removes one field from the lookup response."""
    broken = FastAPI()

    @broken.get("/users/{user_id}")
    def missing_email(user_id: int) -> dict[str, object]:
        user = get_user(user_id)
        user.pop("email")
        return {**user, "active": True}

    broken.include_router(app.router)
    with serving(broken) as url:
        yield url
