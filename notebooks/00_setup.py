# Databricks notebook source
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
