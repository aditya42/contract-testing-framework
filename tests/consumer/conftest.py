"""Consumer fixtures generate only the current run's contracts."""

import shutil
from collections.abc import Generator
from pathlib import Path

import pytest
from pact import Pact

PACT_DIR = Path(__file__).resolve().parents[2] / "pacts"


@pytest.fixture(scope="session", autouse=True)
def clean_old_contracts() -> None:
    shutil.rmtree(PACT_DIR, ignore_errors=True)
    PACT_DIR.mkdir(parents=True)


def contract(consumer: str, provider: str) -> Generator[Pact, None, None]:
    pact = Pact(consumer, provider).with_specification("V4")
    yield pact
    pact.write_file(PACT_DIR)


@pytest.fixture
def user_pact() -> Generator[Pact, None, None]:
    yield from contract("user-consumer", "user-provider")


@pytest.fixture
def directory_pact() -> Generator[Pact, None, None]:
    yield from contract("directory-consumer", "user-provider")


@pytest.fixture
def welcome_pact() -> Generator[Pact, None, None]:
    yield from contract("welcome-consumer", "registration-events")
