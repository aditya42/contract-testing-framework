import pytest
from pact import Pact, match

from contract_framework.consumer.welcome import read_registration


@pytest.mark.consumer_contract
def test_welcome_handler_reads_registration(welcome_pact: Pact) -> None:
    (
        welcome_pact.upon_receiving("a user registration", "Async")
        .with_body(
            {
                "schemaVersion": 1,
                "userId": match.int(456),
                "email": match.regex("bob@example.com", regex=r"^[^@]+@[^@]+\.[^@]+$"),
            },
            content_type="application/json",
        )
        .with_metadata({"eventType": "user.registered"})
    )

    def handle(body: bytes | str | None, metadata: dict[str, object]) -> None:
        event = read_registration(body, metadata)
        assert (event.userId, event.email) == (456, "bob@example.com")

    welcome_pact.verify(handle, "Async")
