"""Read the Pact Broker deployment matrix for the exact versions in a release."""

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import requests

# The original consumer at the last commit before the active field was introduced.
V1 = "e11247e81d11942094d8115f516f5bb9198800e1"
BROKER = os.getenv("PACT_BROKER_BASE_URL", "http://127.0.0.1:9292").rstrip("/")


@dataclass(frozen=True)
class Pair:
    consumer: str
    consumer_version: str
    provider: str
    provider_version: str

    def __post_init__(self) -> None:
        for version in (self.consumer_version, self.provider_version):
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,199}", version):
                raise ValueError(f"Expected an explicit build version, got {version!r}")


def release_versions() -> dict[str, str]:
    build = os.getenv("BUILD_VERSION") or os.getenv("GITHUB_SHA", "")
    consumer = os.getenv("CONSUMER_VERSION", build)
    provider = os.getenv("PROVIDER_VERSION", build)
    return {"build": build, "consumer": consumer, "provider": provider}


def release_plan() -> list[Pair]:
    versions = release_versions()
    consumer, provider = versions["consumer"], versions["provider"]
    return [
        Pair("user-consumer", consumer, "user-provider", provider),
        Pair("directory-consumer", consumer, "user-provider", provider),
        Pair("welcome-consumer", consumer, "registration-events", provider),
        Pair("user-consumer", V1, "user-provider", provider),
    ]


def decision(pair: Pair, response: dict) -> str:
    """Require a single, unignored verification row for the requested pair."""
    rows = response.get("matrix", [])
    if len(rows) != 1 or rows[0].get("ignored"):
        return "unknown"
    row = rows[0]
    for role in ("consumer", "provider"):
        party = row.get(role) or {}
        if party.get("name") != getattr(pair, role):
            return "unknown"
        if (party.get("version") or {}).get("number") != getattr(pair, f"{role}_version"):
            return "unknown"
    success = (row.get("verificationResult") or {}).get("success")
    deployable = response.get("summary", {}).get("deployable")
    if success is True and deployable is True:
        return "verified"
    if success is False and deployable is False:
        return "incompatible"
    return "unknown"


def check_pair(pair: Pair) -> str:
    # Preserve Rack's nested selector order. A dictionary would drop repeated keys.
    params = [
        ("q[][pacticipant]", pair.consumer),
        ("q[][version]", pair.consumer_version),
        ("q[][pacticipant]", pair.provider),
        ("q[][version]", pair.provider_version),
        ("latestby", "cvpv"),
    ]
    response = requests.get(f"{BROKER}/matrix", params=params, timeout=15)
    response.raise_for_status()
    return decision(pair, response.json())


def main() -> int:
    report = Path("reports/can-i-deploy.json")
    report.parent.mkdir(exist_ok=True)
    report.unlink(missing_ok=True)
    rows = []
    for pair in release_plan():
        try:
            status = check_pair(pair)
        except (
            requests.RequestException,
            ValueError,
            TypeError,
            AttributeError,
            KeyError,
        ) as error:
            print(f"Could not evaluate {pair.consumer} / {pair.provider}: {type(error).__name__}")
            status = "unknown"
        rows.append({**asdict(pair), "status": status})
    allowed = bool(rows) and all(row["status"] == "verified" for row in rows)
    summary = json.dumps(
        {"versions": release_versions(), "deployable": allowed, "checks": rows}, indent=2
    )
    print(summary)
    report.write_text(summary + "\n", encoding="utf-8")
    return 0 if allowed else 1


if __name__ == "__main__":
    raise SystemExit(main())
