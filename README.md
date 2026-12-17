# Lakeflow Spark Declarative Pipelines course

Code for the Lakeflow Spark Declarative Pipelines course on Databricks. It generates the data for Solis, the online store whose pipelines we build in the course, and holds the notebooks for the labs.

## Getting started

You need a Databricks workspace. A [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition) account is enough.

1. In your workspace, open **Workspace** in the sidebar, open your **Home** folder, and select **Create** > **Git folder**.
2. Paste this repository's URL into **Git repository URL** and select **Create Git folder**.
3. Open `notebooks/00_setup`, attach it to serverless compute, and run its cells in order.

The setup creates the `solis_dev` catalog with its schemas and volumes, generates Solis's files into the `landing.prepared` volume, and checks them against the reference checksums in this repository.

## How the data reaches the pipelines

The generated files wait in `landing.prepared`, grouped into deliveries such as `d000` and `d001`. Each lab tells you which delivery to release with `release()`, which copies its files into `landing.source_files`, the folder the pipelines read.

| Helper | What it does |
| --- | --- |
| `setup_course()` | Creates the catalog, schemas and volumes, then generates and checks Solis's files |
| `release("d000")` | Copies one delivery's files into `landing.source_files` |
| `released()` | Lists the deliveries released so far |
| `show_release("d000")` | Lists a delivery's files and where they land |
| `verify_setup()` | Checks that the catalog, schemas, volumes and files are ready |
| `reset_lab("setup")` | Empties `landing.source_files` and the release history |

## Repository layout

| Path | What it holds |
| --- | --- |
| `solis_data/config.py` | Names, dates and counts shared by the rest of the code |
| `solis_data/products.py`, `customers.py`, `orders.py` | Solis's products, customers and orders |
| `solis_data/deliveries.py` | Splits the orders into deliveries and writes each one with its manifest |
| `solis_data/checksums.py` | Builds and checks the reference checksums |
| `solis_data/workspace.py` | The helpers above |
| `notebooks/` | The setup notebook, and each chapter's lab notebooks |
| `rebuild_checksums.py` | Rebuilds the reference checksums after a change to the generator |

## Changing the generator

After a change to the generator, raise `DATASET_VERSION` in `config.py`, then rebuild the reference checksums from the repository root and commit `solis_data/reference_checksums.json`:

```bash
python rebuild_checksums.py
```
