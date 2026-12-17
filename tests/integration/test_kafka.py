"""Exercise the producer and handler through a real, single-partition Kafka topic."""

import os
import time
from uuid import uuid4

import pytest
from confluent_kafka import Consumer, KafkaException, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic

from contract_framework.consumer.welcome import read_registration
from contract_framework.provider import repository
from contract_framework.provider.events import registration_event


def wait_for_kafka(admin: AdminClient) -> None:
    deadline = time.monotonic() + 90
    while True:
        try:
            if admin.list_topics(timeout=3).brokers:
                return
        except KafkaException:
            if time.monotonic() >= deadline:
                raise
        if time.monotonic() >= deadline:
            raise TimeoutError("Kafka did not advertise a broker")
        time.sleep(1)


@pytest.mark.integration
def test_registration_round_trip() -> None:
    config = {"bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092")}
    admin = AdminClient(config)
    wait_for_kafka(admin)
    topic = f"users.registered.v1.{uuid4().hex}"
    admin.create_topics([NewTopic(topic, 1, 1)], request_timeout=20)[topic].result(timeout=25)
    try:
        user = repository.create_user("Bob", "bob@example.com")
        event = registration_event(user)
        producer = Producer({**config, "acks": "all", "message.timeout.ms": 15000})
        delivered = []
        producer.produce(
            topic,
            key=event.key,
            value=event.value,
            headers=list(event.headers.items()),
            on_delivery=lambda error, record: delivered.append((error, record.offset())),
        )
        assert producer.flush(20) == 0
        assert delivered == [(None, 0)]

        consumer = Consumer({**config, "group.id": topic, "enable.auto.commit": False})
        try:
            consumer.assign([TopicPartition(topic, 0, 0)])
            record = consumer.poll(timeout=20)
            assert record is not None, "Kafka did not return the registration"
            assert record.error() is None, record.error()
            assert (record.topic(), record.partition(), record.offset()) == (topic, 0, 0)
            assert record.key() == str(user["id"]).encode()
            headers = {k: v.decode() for k, v in record.headers()}
            result = read_registration(record.value(), headers)
            assert (result.userId, result.email) == (user["id"], user["email"])
        finally:
            consumer.close()
    finally:
        admin.delete_topics([topic], request_timeout=20)[topic].result(timeout=25)
