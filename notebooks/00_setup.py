# Databricks notebook source
# MAGIC %md
# MAGIC # Setting Up Solis's Data
# MAGIC Attach this notebook to serverless compute and run the cells in order.

# COMMAND ----------

from solis_data import setup_course, release, released, show_release, verify_setup
setup_course()

# COMMAND ----------

release("d000")

# COMMAND ----------

released()

# COMMAND ----------

show_release("d000")

# COMMAND ----------

verify_setup()
