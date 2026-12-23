import json
from datetime import datetime, timezone

from . import config as C
from .workspace import PREPARED, landed_windows, read_json, read_manifest, write_json

# Each topic gets the course's events once, so the counts in bronze match the manifest
PUBLISH_LOG = f"{PREPARED}/_course/publish_log.json"


def producer_options():
    """Connection options for sending events to Confluent Cloud, read from the course's secret scope"""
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


def prepared_events(day, name):
    """Read the Kafka events prepared for a day, once that day has landed"""
    if day not in landed_windows():
        raise ValueError(f"Run land_day(\"{day}\") first.")

    manifest = read_manifest(day)
    path = next(e["path"] for e in manifest["kafka_events"] if e["path"].endswith(f"{name}.json"))
    with open(f"{PREPARED}/{day}/{path}") as f:
        return [json.loads(line) for line in f]


def publish(topic, events):
    """Send events to a Kafka topic, keyed by order_id. A topic only gets them once."""
    log = read_json(PUBLISH_LOG, [])
    if topic in [entry["topic"] for entry in log]:
        print(f"{topic} already has the course's events. Nothing to do.")
        return

    from pyspark.sql import SparkSession

    spark = SparkSession.getActiveSession()
    messages = [(str(e["order_id"]), json.dumps(e)) for e in events]
    (spark.createDataFrame(messages, "key string, value string")
        .write.format("kafka")
        .options(**producer_options())
        .option("topic", topic)
        .save())

    # Record the topic only once every event is sent
    log.append({"topic": topic, "events": len(events),
                "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    write_json(PUBLISH_LOG, log)
    print(f"Published {len(events)} events to {topic}")


# ============================================
# THE COURSE'S KAFKA EVENTS
# ============================================
def publish_apac_orders():
    """Chapter 5: the APAC live feed, starting with the last week of January sent again"""
    publish(C.APAC_ORDERS_TOPIC, prepared_events(C.APAC_LAUNCH_DAY.isoformat(), "apac_orders"))


def publish_retention_test():
    """Chapter 10: a copy of the APAC events in a topic that deletes old messages quickly"""
    publish(C.RETENTION_TOPIC, prepared_events(C.APAC_LAUNCH_DAY.isoformat(), "apac_orders"))
