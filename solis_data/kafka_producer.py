import json

from . import config as C
from .workspace import PREPARED, read_manifest, released_ids


def kafka_options():
    """Connection options for Confluent Cloud, read from the course's secret scope"""
    from databricks.sdk.runtime import dbutils

    api_key = dbutils.secrets.get(C.KAFKA_SECRET_SCOPE, "api_key")
    api_secret = dbutils.secrets.get(C.KAFKA_SECRET_SCOPE, "api_secret")
    return {
        "kafka.bootstrap.servers": dbutils.secrets.get(C.KAFKA_SECRET_SCOPE, "bootstrap_servers"),
        "kafka.security.protocol": "SASL_SSL",
        "kafka.sasl.mechanism": "PLAIN",
        "kafka.sasl.jaas.config": (
            "kafkashaded.org.apache.kafka.common.security.plain.PlainLoginModule required "
            f'username="{api_key}" password="{api_secret}";'
        ),
    }


def prepared_events(release_id, name):
    """Read the Kafka events a delivery holds, once the delivery has been released"""
    if release_id not in released_ids():
        raise ValueError(f"Release {release_id} first.")

    manifest = read_manifest(release_id)
    path = next(e["path"] for e in manifest["kafka_events"] if e["path"].endswith(f"{name}.json"))
    with open(f"{PREPARED}/{release_id}/{path}") as f:
        return [json.loads(line) for line in f]


def publish(topic, events):
    """Send events to a Kafka topic, keyed by order_id"""
    from pyspark.sql import SparkSession

    spark = SparkSession.getActiveSession()
    messages = [(str(e["order_id"]), json.dumps(e)) for e in events]
    (spark.createDataFrame(messages, "key string, value string")
        .write.format("kafka")
        .options(**kafka_options())
        .option("topic", topic)
        .save())
    print(f"Published {len(events)} events to {topic}")


# ============================================
# THE COURSE'S KAFKA EVENTS
# ============================================
def publish_demo_checkouts():
    """Chapter 2: live checkouts for the Kafka demo"""
    publish(C.CHECKOUT_TOPIC, prepared_events("d001", "checkout_events"))


def publish_apac_orders():
    """Chapter 5: the APAC live feed, starting with the last week of January sent again"""
    publish(C.APAC_ORDERS_TOPIC, prepared_events("d007_02", "apac_orders"))


def publish_retention_test():
    """Chapter 10: a copy of the APAC events in a topic that deletes old messages quickly"""
    publish(C.RETENTION_TOPIC, prepared_events("d007_02", "apac_orders"))
