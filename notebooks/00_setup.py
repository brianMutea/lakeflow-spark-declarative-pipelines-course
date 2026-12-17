# Databricks notebook source
# MAGIC %md
# MAGIC # Setting Up Solis's Data
# MAGIC Attach this notebook to serverless compute and run the cells in order.

# COMMAND ----------

from solis_data import setup_solis_data, release, released, show_release, verify_setup

# COMMAND ----------

setup_solis_data()

# COMMAND ----------

release("d000")

# COMMAND ----------

released()

# COMMAND ----------

show_release("d000")

# COMMAND ----------

verify_setup()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Starting the setup lab again
# MAGIC To repeat this lab from the beginning, run `reset_lab("setup")` after importing it with `from solis_data import reset_lab`. It empties `landing.source_files` and clears the release history, so `d000` can be released again. The prepared files in `landing.prepared` stay as they are.
