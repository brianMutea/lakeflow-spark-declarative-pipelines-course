# Databricks notebook source
# MAGIC %md
# MAGIC # Setting Up Solis's Data
# MAGIC Attach this notebook to serverless compute and run the cells in order.

# COMMAND ----------

from solis_data import setup_course
setup_course()

# COMMAND ----------

from solis_data import release, released, show_release, verify_setup
release("d000")

# COMMAND ----------

released()
show_release("d000")

# COMMAND ----------

verify_setup()
