# Lakeflow Spark Declarative Pipelines course

Code for the Lakeflow Spark Declarative Pipelines course on Databricks. It generates the data for Solis, the online store whose pipelines we build in the course, and holds the notebooks for the labs.

## Getting started

You need a Databricks workspace. A [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition) account is enough.

1. In your workspace, open **Workspace** in the sidebar, open your **Home** folder, and select **Create** > **Git folder**.
2. Paste this repository's URL into **Git repository URL** and select **Create Git folder**.
3. Open `notebooks/00_setup`, attach it to serverless compute, and run its cells in order.

The setup creates the `solis_dev` catalog with its schemas and volumes, generates all of Solis's data for the course into the `landing.prepared` volume, and checks it against the reference checksums in this repository.

## How the data reaches the pipelines

Solis's data comes from five systems: the order system, the payment provider, the warehouse, the customer system and the catalog system. The generated files wait in `landing.prepared`, grouped into deliveries from `d000` to `d014_02`. Each lab tells you which delivery to release next, and `release()` copies its files into `landing.source_files`, the folder the pipelines read.

| Helper | What it does |
| --- | --- |
| `setup_solis_data()` | Creates the catalog, schemas and volumes, then generates and checks Solis's files |
| `release("d000")` | Copies one delivery's files into `landing.source_files` |
| `released()` | Lists the deliveries released so far |
| `show_release("d000")` | Lists a delivery's files and where they land |
| `check_results("d001")` | Compares your tables with the expected results for a delivery |
| `verify_setup()` | Checks that the catalog, schemas, volumes and files are ready |
| `reset_lab("setup")` | Empties `landing.source_files` and the release history |

## Kafka

From Chapter 5, some labs read from Kafka on Confluent Cloud. The helpers `publish_apac_orders()` and `publish_retention_test()` send the course's events to your topics, and each topic gets them only once, so your counts match the expected results. They read your Confluent Cloud connection details from a Databricks secret scope named `solis_kafka`, with the keys `bootstrap_servers`, `api_key` and `api_secret`. Chapter 5 walks through creating it.

## Repository layout

| Path | What it holds |
| --- | --- |
| `solis_data/config.py` | Names, dates and counts shared by the rest of the code |
| `solis_data/products.py`, `customers.py`, `orders.py` | Solis's catalog, customers and orders |
| `solis_data/payments.py`, `shipments.py`, `settlements.py` | Payments, shipments and the payment provider's settlements |
| `solis_data/deliveries.py` | Splits the business history into deliveries |
| `solis_data/files.py` | Writes each delivery's files and its manifest |
| `solis_data/checksums.py` | Builds and checks the reference checksums |
| `solis_data/workspace.py`, `testkit.py`, `kafka_producer.py` | The helpers above |
| `notebooks/` | The setup notebook, and each chapter's lab notebooks |
| `rebuild_checksums.py` | Rebuilds the reference checksums after a change to the generator |

## Changing the generator

After a change to the generator, raise `DATASET_VERSION` in `config.py`, then rebuild the reference checksums from the repository root and commit `solis_data/reference_checksums.json`:

```bash
python rebuild_checksums.py
```
