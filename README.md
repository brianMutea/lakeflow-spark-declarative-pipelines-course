# Lakeflow Spark Declarative Pipelines course

In this course, we build data pipelines for Solis, an online store. You can browse the [CSV and JSON files](course_dataset/) by the day they land, without running any code.

For the labs, the setup notebook generates the same files in your Databricks workspace. You don't need to upload them yourself.

## Getting started

You need a Databricks workspace. A [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition) account is enough.

1. In your workspace, open **Workspace** in the sidebar, open your **Home** folder, and select **Create** > **Git folder**.
2. Paste this repository's URL into **Git repository URL** and select **Create Git folder**.
3. Open `notebooks/00_setup`, attach it to serverless compute, and run its cells in order.

The setup creates the `solis_dev` catalog with its schemas and volumes, generates all of Solis's data for the course into the `landing.prepared` volume, and checks it against the reference checksums in this repository. The notebook then runs `load_history()`, which lands 2025's files in `landing.source_files`, the volume our pipelines read from.

## How the data reaches the pipelines

Solis's data comes from five systems: the order system, the payment provider, the warehouse, the customer system and the catalog system. The generated files wait in `landing.prepared`, grouped by the day they land. `load_history()` lands everything that arrived in 2025, and from there each lab tells you which day to land next with `land_day()`.

Our pipeline runs at 2 a.m. UTC, and that's the cut-off for the files it picks up. `land_day("2026-01-01")` lands every file that arrived after 02:00 on January 1 and up to 02:00 on January 2. Orders come in until midnight, so each day's order export arrives after midnight and lands with that day. Days land in order, so everyone starts each lab with the same files.

Folders are named by business date, the day the records belong to, for example `oms/order_events/eu/2025-12-31/`. A file that arrives on time is named by its business date too, like `orders_eu_20251231_001.json`. A file that arrives after the 2 a.m. run is late. It stays in its business-date folder and is named by the day it arrived, like `2025-12-31/orders_eu_20260101_001.json`, and it lands with that day. Every source lands every day, even before a chapter's pipeline reads it. The APAC partner marketplace's past orders are the exception to the daily folders: they arrive once, as monthly files in `oms/order_history/apac/`.

| Helper | What it does |
| --- | --- |
| `setup_solis_data()` | Creates the catalog, schemas and volumes, then generates and checks Solis's files |
| `load_history()` | Lands every file that arrived in 2025 |
| `land_day("2026-01-01")` | Lands one day's files. `land_day("2026-01-08", "2026-02-01")` lands every day in between too |
| `landed()` | Lists what has landed so far |
| `show_day("2026-01-01")` | Shows a day's files and where they land. Any 2025 date shows the history |
| `check_results("2026-01-01")` | Compares your tables with what they should hold once everything up to that day has landed |
| `verify_setup()` | Checks that the catalog, schemas, volumes and files are ready |
| `reset_lab("setup")` | Empties `landing.source_files` and the landing log |

## Kafka

From Chapter 5, some labs read from Kafka on Confluent Cloud. The helpers `publish_apac_orders()` and `publish_retention_test()` send the course's events to your topics, and each topic gets them only once, so your counts match the expected results. They read your Confluent Cloud connection details from a Databricks secret scope named `solis_kafka`, with the keys `bootstrap_servers`, `api_key` and `api_secret`. Chapter 5 walks through creating it.

## Repository layout

| Path | Purpose |
| --- | --- |
| [`course_dataset/`](course_dataset/) | Solis's CSV and JSON files, grouped by the day they land |
| [`solis_data/`](solis_data/) | The Python package that generates, lands and checks Solis's data |
| [`notebooks/`](notebooks/) | The setup notebook and the notebooks for each chapter's labs |
| `solis_data/config.py` | Names, dates and counts shared by the rest of the code |
| `solis_data/products.py`, `customers.py`, `orders.py` | Solis's catalog, customers and orders |
| `solis_data/payments.py`, `shipments.py`, `settlements.py` | Payments, shipments and the payment provider's settlements |
| `solis_data/landing.py` | Writes each source's files and the time each one arrives |
| `solis_data/files.py` | Groups the files into landing days and writes each day's manifest |
| `solis_data/checksums.py` | Builds and checks the reference checksums |
| `solis_data/workspace.py`, `testkit.py`, `kafka_producer.py` | The helpers above |
| `rebuild_checksums.py` | Rebuilds the reference checksums after a change to the generator |

## Updating the course dataset

You can skip this section if you're following the labs.

If you change what the generator produces, such as adding a field to an export or moving a file to another day, update the dataset version, the reference checksums and the files in `course_dataset/` together. If the generated files and manifests stay the same, you can leave all three unchanged.

1. Increase `DATASET_VERSION` in `solis_data/config.py`. The setup notebook uses this version to decide whether to regenerate the prepared files in an existing workspace.
2. From the repository root, run `python rebuild_checksums.py`. This updates `solis_data/reference_checksums.json`, which the setup notebook uses to check the generated files. The script leaves `course_dataset/` unchanged.
3. Generate a fresh copy of the files in a new folder. Run this command from the repository root:

   ```bash
   python -c "from solis_data.landing import write_landing_files; write_landing_files('new_files')"
   ```

4. Replace the folders in `course_dataset/` with the ones from `new_files/`. Keep the directory structure and leave out each `manifest.json`. The manifests contain expected lab results.
5. Review the changes and commit the generator edits, version change, reference checksums and updated dataset together. Leave `new_files/` out of the commit.
