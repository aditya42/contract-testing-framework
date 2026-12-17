# Consumer-driven contract testing framework

[![Contract Tests](https://github.com/aditya42/contract-testing-framework/actions/workflows/contract-tests.yml/badge.svg)](https://github.com/aditya42/contract-testing-framework/actions/workflows/contract-tests.yml)

Can the account service add an `active` flag and still serve the previous release? Can the registration publisher change `userId` to a string? This project answers both questions with **Pact V4**, **FastAPI**, **pytest**, a PostgreSQL-backed **Pact Broker** and a real **Apache Kafka** node.

## Release checks

| Consumer | Provider | Required behavior |
| --- | --- | --- |
| `user-consumer` | `user-provider` | Read and create users, parse timestamps and handle a missing user |
| `directory-consumer` | `user-provider` | Read a user's ID, name and boolean account status |
| `welcome-consumer` | `registration-events` | Parse a JSON registration with an integer user ID, email, schema version and event headers |
| [Original account client](contracts/v1/user-consumer-user-provider.json) | `user-provider` | Keep the three interactions from [commit e11247e](https://github.com/aditya42/contract-testing-framework/commit/e11247e81d11942094d8115f516f5bb9198800e1) working |

The new account status is an additive change. The older client accepts the additional field. A test-only provider removes `email` and must produce a Pact body mismatch and a failed Broker verification under a separate version. A second negative test changes the event's `userId` to text and checks the specific mismatch path.

## Run locally

Use Python 3.11 or newer, Git and Make. The full integration run also needs Docker Compose v2. CI runs Python 3.13.

```bash
python3 -m venv .venv
source .venv/bin/activate
make install
make contract-test
```

This runs lint, unit tests, consumer tests, direct API checks, provider verification and both breaking-change tests. All HTTP servers use loopback and dynamically assigned ports. Pact analytics are disabled in the test configuration.

Run the full release check and inspect the results before removing the disposable services.

```bash
make quality-gate
# Open reports/contract-quality-report.html and http://127.0.0.1:9292
make services-down
```

Compose binds the Broker to loopback port 9292 and Kafka to loopback port 9092. PostgreSQL stays on the Compose network. `make services-down` removes this Compose project's temporary volumes and Broker history. The reports remain on disk. If a check fails, inspect `docker compose logs` before cleanup.

## How a change reaches the gate

```mermaid
flowchart TD
    A[Consumer tests] --> B[HTTP and message pacts]
    B --> C[Pact Broker]
    D[Archived v1 pact] --> C
    C --> E[FastAPI verification]
    C --> F[Message verification]
    E --> G[Broker verification results]
    F --> G
    G --> H[Exact version checks]
    H --> I[Release report]
    J[Kafka round trip] --> I
    K[Breaking change controls] --> I
```

1. Consumers exercise real client code against Pact mocks and an asynchronous message handler. Contracts are regenerated in `pacts/`. The archived v1 contract lives outside the generated directory.
2. [Provider verification](src/contract_framework/verification.py) sets up deterministic states for existing and missing users and creation. The event verifier calls the same serializer used by Kafka.
3. The [Broker suite](tests/integration/test_broker.py) publishes each consumer version, selects it by its own build tag and publishes results for the provider version. The intentionally broken variant uses a separate version ending in `-missing-email`.
4. The [deployment check](src/contract_framework/broker.py) queries the Broker matrix for the four exact version pairs. Each needs one matching successful verification and a positive Broker decision. A missing, stale, ambiguous or failed result blocks the command. A live Broker test also checks that an unverified provider version cannot pass.
5. The [Kafka test](tests/integration/test_kafka.py) creates a unique topic, waits for delivery acknowledgment, consumes the record and checks the partition, offset, key, headers and payload. It deletes the topic on exit. This exercises real transport separately from Pact message matching.

## Reproduce a version decision

Each JUnit file records the build and both participant versions. The report blocks the release if these differ across stages. CI uses the commit SHA. Local builds default to `local-<short SHA>`. Use fresh version IDs when testing changed code in a working tree against a running Broker. Consumer and provider versions can advance independently.

```bash
export CONSUMER_VERSION=client-2 PROVIDER_VERSION=service-7
make contract-test
make services-up
make integration-test
make report

# Read-only query of the current versions
make can-i-deploy

# Expected nonzero exit for the deliberately incompatible provider
PROVIDER_VERSION=service-7-missing-email make can-i-deploy

# Restore the candidate's report and remove the lab
make can-i-deploy
make report
make services-down
```

`make can-i-deploy` writes `reports/can-i-deploy.json` and returns zero only when every required pair is verified. `PACT_BROKER_BASE_URL` defaults to `http://127.0.0.1:9292`. The publishing suite is restricted to a local test Broker. `KAFKA_BOOTSTRAP_SERVERS` defaults to `127.0.0.1:9092`. Use a disposable Kafka cluster that allows topic creation and deletion.

## CI evidence

[GitHub Actions](.github/workflows/contract-tests.yml) runs on pushes and pull requests to `main` and can be started manually. Each run uses new services, checks compatibility and uploads `contract-test-artifacts` for 14 days. This workflow evaluates releases without deploying any application.

| Evidence | What to inspect |
| --- | --- |
| `reports/contract-quality-report.html` | Standalone release summary, versions and expandable test results |
| `reports/can-i-deploy.json` | Machine-readable release decision |
| `reports/negative-control.json` | The deliberately rejected provider and mismatch reason |
| `reports/*.xml` and per-stage HTML | JUnit results and individual failure details |
| `pacts/` and `contracts/v1/` | Current contracts and the preserved account consumer contract |

For a new interaction, add a consumer test, define any provider state in the verifier and rerun `make contract-test`. For a new participant pair, also extend `release_plan()` and the Broker verification suite. Keep released fixtures immutable and add a new versioned directory when another supported client needs to be preserved.
