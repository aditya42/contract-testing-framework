import pytest
from pact import Pact, match

from contract_framework.consumer.directory import DirectoryEntry, lookup


@pytest.mark.consumer_contract
def test_directory_reads_account_status(directory_pact: Pact) -> None:
    (
        directory_pact.upon_receiving("an account status lookup for the directory")
        .given("user exists", id=123, name="Alice", email="alice@example.com")
        .with_request("GET", "/users/123")
        .will_respond_with(200)
        .with_body(
            {"id": 123, "name": match.str("Alice"), "active": match.bool(True)},
            content_type="application/json",
        )
    )
    with directory_pact.serve() as server:
        assert lookup(str(server.url), 123) == DirectoryEntry(id=123, name="Alice", active=True)
