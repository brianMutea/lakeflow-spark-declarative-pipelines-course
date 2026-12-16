# Lakeflow Spark Declarative Pipelines course

This repository holds the code for the Lakeflow Spark Declarative Pipelines course on Databricks. It generates the data for Solis, the online store we build pipelines for throughout the course, and provides the notebooks we use in the labs.

## Getting started

You need a Databricks workspace. A free [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition) account is enough.

1. In your workspace, open **Workspace** in the sidebar, open your **Home** folder, and select **Create** > **Git folder**.
2. Paste this repository's URL into **Git repository URL**, keep the suggested folder name, and select **Create Git folder**.
3. Open `notebooks/00_setup`, attach it to serverless compute, and run its cells in order.

The setup creates the `solis_dev` catalog with its schemas and volumes, generates Solis's files into the `landing.prepared` volume, and checks each file against the reference checksums in this repository. Everyone who runs it gets exactly the same files.

## How the course delivers data

Our pipelines read files from the `landing.source_files` volume, which starts empty. The generated files wait in `landing.prepared`, grouped into deliveries with IDs such as `d000` and `d001`. Each lab tells you which delivery to release next, so files reach the pipeline at the moment the lab needs them.

These helpers come from the `solis_data` package in this repository:

| Helper | What it does |
| --- | --- |
| `setup_course()` | Creates the catalog, schemas and volumes, then generates and checks Solis's files |
| `release("d000")` | Copies one delivery's files into `landing.source_files` |
| `released()` | Lists the deliveries released so far |
| `show_release("d000")` | Lists a delivery's files and where they land |
| `verify_setup()` | Checks that the catalog, schemas, volumes and files are ready |
| `reset_lab("setup")` | Empties `landing.source_files` and the release history, so the setup lab can start again |

Deliveries go out in a fixed order, and releasing the same delivery twice does nothing.

## Repository layout

| Path | What it holds |
| --- | --- |
| `solis_data/` | The data generator and the course helpers |
| `notebooks/` | The setup notebook, and each chapter's lab notebooks as they're added |
| `tests/` | Local checks for the generator and helpers |
| `tools/` | A script that rebuilds the reference checksums |

## For maintainers

Run the local checks from the repository root:

```bash
python tests/test_local.py
```

After changing the generator, rebuild the reference checksums and commit the updated `solis_data/reference_checksums.json`:

```bash
python tools/make_reference_checksums.py
```
