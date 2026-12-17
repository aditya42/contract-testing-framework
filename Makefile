.PHONY: install clean lint unit consumer provider-api provider contract-test test \
        services-up services-down broker-test kafka-test can-i-deploy integration-test \
        quality-gate report
.NOTPARALLEL:

export PACT_DO_NOT_TRACK := true
export BUILD_VERSION ?= $(or $(GITHUB_SHA),local-$(shell git rev-parse --short=12 HEAD))
# One HTML report and one JUnit file per independent stage.
report_flags = --html=reports/$(1).html --self-contained-html --junitxml=reports/$(1).xml

install:
	python -m pip install --upgrade pip
	python -m pip install -e ".[dev]"

clean:
	rm -rf pacts reports .pytest_cache .coverage htmlcov
	mkdir -p pacts reports

lint:
	ruff check src tests scripts
	ruff format --check src tests scripts

unit:
	pytest tests/unit $(call report_flags,unit)

consumer:
	pytest tests/consumer -m consumer_contract $(call report_flags,consumer-contract)

provider-api:
	pytest tests/provider/test_provider_api.py -m provider_api $(call report_flags,provider-api)

provider:
	pytest tests/provider -m provider_contract $(call report_flags,provider-contract)

contract-test: clean lint unit consumer provider-api provider

test: contract-test

services-up:
	docker compose up -d

services-down:
	docker compose down --volumes

broker-test:
	pytest tests/integration/test_broker.py -m integration $(call report_flags,broker)

kafka-test:
	pytest tests/integration/test_kafka.py -m integration $(call report_flags,kafka)

can-i-deploy:
	python -m contract_framework.broker

integration-test: kafka-test broker-test can-i-deploy

quality-gate: contract-test services-up integration-test report

report:
	python scripts/report.py
