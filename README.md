# Solis course data

The Solis dataset and course helpers for the Lakeflow Spark Declarative Pipelines course.

## Use it in Databricks

1. Sign in to [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition).
2. Add this repository to your workspace as a Git folder.
3. Open `notebooks/00_setup` in the Git folder, attach it to serverless compute, and run its cells in order.

## Repository layout

| Path | What it holds |
| --- | --- |
| `solis_data/` | The data generator and the course helpers |
| `notebooks/` | The setup notebook, and the lab notebooks as chapters are added |
| `tests/` | Local checks for maintainers |
| `tools/` | Maintainer scripts, such as rebuilding the reference checksums |

## What version 0.1.0 contains

| Delivery | Contents |
| --- | --- |
| `d000` | Product reference, 150 products |
| `d001` | US and EU order history for 2025, one file per region per day |
| `d002` | January 1, 2026, plus a late EU export for December 31 |
| `d003_01` | January 2, 2026, with a new field |
| `d003_02` | January 3, 2026, with a type mismatch |
| `d003_03` | January 4, 2026, with a malformed line |

Later deliveries (payments onward) arrive in the next version.

## Helpers

| Helper | What it does |
| --- | --- |
| `setup_course()` | Creates the catalog, schemas and volumes, generates the data into `landing.prepared`, and checks every file |
| `release("d000")` | Delivers one release into `landing.source_files`, in course order |
| `released()` | Lists the deliveries released so far |
| `show_release("d000")` | Lists a delivery's files and where they land |
| `verify_setup()` | Checks that the workspace is ready |
| `reset_lab("setup")` | Empties `landing.source_files` and the release history |

## For course maintainers

Run the local checks from the repository root with `python tests/test_local.py`. After changing the generator, run `python tools/make_reference_checksums.py` and commit the updated `solis_data/reference_checksums.json`.
