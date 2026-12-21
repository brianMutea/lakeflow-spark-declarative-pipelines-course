# Lakeflow Spark Declarative Pipelines course

In this course, we build data pipelines for Solis, an online store. You can browse the [CSV and JSON files](course_dataset/) by delivery without running any code.

For the labs, the setup notebook generates the same files in your Databricks workspace. You don't need to upload them yourself.

## Getting started

You need a Databricks workspace. A [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition) account is enough.

1. In your workspace, open **Workspace** in the sidebar, open your **Home** folder, and select **Create** > **Git folder**.
2. Paste this repository's URL into **Git repository URL** and select **Create Git folder**.
3. Open `notebooks/00_setup`, attach it to serverless compute, and run its cells in order.

The setup creates the `solis_dev` catalog with its schemas and volumes, generates all of Solis's data for the course into the `landing.prepared` volume, and checks it against the reference checksums in this repository.

## How the data reaches the pipelines

Solis's data comes from five systems: the order system, the payment provider, the warehouse, the customer system and the catalog system. The generated files wait in `landing.prepared`, grouped into deliveries from `d000` to `d014_02`. Each lab tells you which delivery to release next, and `release()` copies its files into `landing.source_files`, the volume our pipelines read from.

| Helper | What it does |
| --- | --- |
| `setup_solis_data()` | Creates the catalog, schemas and volumes, then generates and checks Solis's files |
| `release("d000")` | Copies one delivery's files into `landing.source_files` |
| `released()` | Lists the deliveries released so far |
| `show_release("d000")` | Shows a delivery's status, file names and destination paths |
| `check_results("d001")` | Compares your tables with the expected results for a delivery |
| `verify_setup()` | Checks that the catalog, schemas, volumes and files are ready |
| `reset_lab("setup")` | Empties `landing.source_files` and the release history |

## Kafka

From Chapter 5, some labs read from Kafka on Confluent Cloud. The helpers `publish_apac_orders()` and `publish_retention_test()` send the course's events to your topics, and each topic gets them only once, so your counts match the expected results. They read your Confluent Cloud connection details from a Databricks secret scope named `solis_kafka`, with the keys `bootstrap_servers`, `api_key` and `api_secret`. Chapter 5 walks through creating it.

## Repository layout

| Path | Purpose |
| --- | --- |
| [`course_dataset/`](course_dataset/) | Solis's CSV and JSON files, grouped by delivery ID |
| [`solis_data/`](solis_data/) | The Python package that generates, releases and checks Solis's data |
| [`notebooks/`](notebooks/) | The setup notebook and the notebooks for each chapter's labs |
| `solis_data/config.py` | Names, dates and counts shared by the rest of the code |
| `solis_data/products.py`, `customers.py`, `orders.py` | Solis's catalog, customers and orders |
| `solis_data/payments.py`, `shipments.py`, `settlements.py` | Payments, shipments and the payment provider's settlements |
| `solis_data/deliveries.py` | Splits the business history into deliveries |
| `solis_data/files.py` | Writes each delivery's files and its manifest |
| `solis_data/checksums.py` | Builds and checks the reference checksums |
| `solis_data/workspace.py`, `testkit.py`, `kafka_producer.py` | The helpers above |
| `rebuild_checksums.py` | Rebuilds the reference checksums after a change to the generator |

## Updating the course dataset

These steps are for anyone maintaining the generator. You can skip them when following the labs.

If you change what the generator produces, such as adding a field to an export or moving a file to another delivery, update the dataset version, the reference checksums and the files in `course_dataset/` together. If the generated files and manifests stay the same, you can leave all three unchanged.

1. Increase `DATASET_VERSION` in `solis_data/config.py`. The setup notebook uses this version to decide whether to regenerate the prepared files in an existing workspace.
2. From the repository root, run `python rebuild_checksums.py`. This updates `solis_data/reference_checksums.json`, which the setup notebook uses to check the generated files. The script leaves `course_dataset/` unchanged.
3. Generate a fresh copy of the deliveries in a new folder. Run this command from the repository root:

   ```bash
   python -c "from solis_data.deliveries import write_deliveries; write_deliveries('new_deliveries')"
   ```

4. Replace the delivery folders in `course_dataset/` with the ones from `new_deliveries/`. Keep the directory structure and leave out each `manifest.json`. The manifests contain expected lab results.
5. Review the changes and commit the generator edits, version change, reference checksums and updated dataset together. Leave `new_deliveries/` out of the commit.
