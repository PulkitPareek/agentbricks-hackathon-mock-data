# Databricks notebook source
# MAGIC %md
# MAGIC # Agent Bricks Hackathon — Load Mock Data
# MAGIC
# MAGIC One-shot loader for the hackathon seed data. Run this once per hackathon team
# MAGIC schema to land all 11 Delta tables and 4 UC Volumes.
# MAGIC
# MAGIC **Set `CATALOG` and `SCHEMA` below, then `Run All`.**
# MAGIC
# MAGIC Expected runtime: ~5–10 minutes on a Shared Serverless SQL Warehouse.

# COMMAND ----------
# DBTITLE 1,Configuration — set CATALOG and SCHEMA, then Run All

# The catalog you have CREATE SCHEMA on (created by your workspace admin).
CATALOG = "agentbricks_hackathon"

# Where the seed (read-only) data lives. All teams share this schema.
SCHEMA = "shared"

# Where this repo is cloned in your workspace. /Workspace/Repos/<user>/<repo>
# Defaults to the directory containing this notebook (Databricks Repos resolves it).
import os
REPO_PATH = os.path.dirname(os.path.dirname(os.path.abspath("__file__")))
SEED_DATA = os.path.join(REPO_PATH, "seed_data")

print(f"Loading into: {CATALOG}.{SCHEMA}")
print(f"Source data : {SEED_DATA}")

# COMMAND ----------
# DBTITLE 1,Create catalog (if not exists) + schema + Volumes

spark.sql(f"CREATE CATALOG IF NOT EXISTS {CATALOG} COMMENT 'Agent Bricks Hackathon — synthetic claims-audit data. No PHI/PII.'")
spark.sql(f"CREATE SCHEMA  IF NOT EXISTS {CATALOG}.{SCHEMA} COMMENT 'Shared seed data — read-only for all participants.'")

for vol, comment in [
    ("claims_inbound",  "Scanned paper claim PDFs (UB-04 + CMS-1500) — input to C1 OCR"),
    ("policy_docs",     "Active Health Plan policy PDFs — input to C3/C4 KAs"),
    ("policy_archive",  "Superseded policy PDFs — keep OUT of the KA"),
    ("oop_policy",      "Out-of-Pocket policy POL-BEN-2024-015 — input to C5 KA"),
]:
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.{vol} COMMENT '{comment}'")

print(f"Catalog + schema + 4 Volumes ready in {CATALOG}.{SCHEMA}")

# COMMAND ----------
# DBTITLE 1,Helpers — load CSVs and JSON into Delta tables

import json
from pathlib import Path

def load_csv(rel_path: str, table_name: str, comment: str = "", schema_hint: str | None = None):
    """Read a CSV from the repo and write it as a Delta table."""
    src = f"file:{Path(SEED_DATA) / rel_path}"
    fqn = f"{CATALOG}.{SCHEMA}.{table_name}"
    reader = (
        spark.read.format("csv")
        .option("header", "true")
        .option("inferSchema", "true" if schema_hint is None else "false")
    )
    if schema_hint:
        reader = reader.schema(schema_hint)
    df = reader.load(src)
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(fqn)
    if comment:
        spark.sql(f"COMMENT ON TABLE {fqn} IS '{comment}'")
    n = spark.table(fqn).count()
    print(f"  {table_name:35s} {n:5d} rows")

def load_json(rel_path: str, table_name: str, comment: str = ""):
    """Read a JSON array from the repo and write it as a Delta table."""
    src = f"file:{Path(SEED_DATA) / rel_path}"
    fqn = f"{CATALOG}.{SCHEMA}.{table_name}"
    df = spark.read.option("multiline", "true").json(src)
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(fqn)
    if comment:
        spark.sql(f"COMMENT ON TABLE {fqn} IS '{comment}'")
    n = spark.table(fqn).count()
    print(f"  {table_name:35s} {n:5d} rows")


# COMMAND ----------
# DBTITLE 1,Load Facets tables

print("Loading Facets tables...")
load_csv("facets/claim_header.csv",     "facets_claim_header",     "Facets primary claim records. Pivot on claim_id.")
load_csv("facets/auth_summary.csv",     "facets_auth_summary",     "What Facets surfaces about an auth — not always correct.")
load_csv("facets/benefit_summary.csv",  "facets_benefit_summary",  "Per-member benefit details: copay, coinsurance, OOP max.")
load_csv("facets/accumulators.csv",     "facets_accumulators",     "YTD per-member accumulator dollars (OOP, deductible, copay).")
load_csv("facets/claim_history.csv",    "facets_claim_history",    "Prior claims for 90-day lookback. service_from_date is the column to use.")

# COMMAND ----------
# DBTITLE 1,Load Care Advance, Cognos, CMS reference

print("Loading Care Advance, Cognos, CMS reference...")
load_json("care_advance/authorizations.json", "care_advance_authorizations", "Care Advance authorizations — source of truth for C4.")
load_csv("cognos/accumulator_report.csv",     "cognos_accumulator_report",   "Cognos BI view of accumulators — lags Facets up to 24h.")
load_csv("cms_public/icd10_hierarchy.csv",    "cms_icd10_hierarchy",         "ICD-10-CM hierarchy with categories and chapters.")
load_csv("cms_public/hcc_mappings.csv",       "cms_hcc_mappings",            "ICD-10 to HCC mapping with RAF weights. Deterministic lookup, not LLM guess.")
load_csv("cms_public/ccs_categories.csv",     "cms_ccs_categories",          "ICD-10 to AHRQ CCSR grouping.")

# COMMAND ----------
# DBTITLE 1,Load Quick Claim manifest

print("Loading Quick Claim manifest...")
load_csv("quick_claim/paper_claim_manifest.csv", "quick_claim_manifest", "image_id to claim_id mapping plus form_type hint.")

# COMMAND ----------
# DBTITLE 1,Create audit_decisions writeback table (cross-cutting)

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {CATALOG}.{SCHEMA}.audit_decisions (
  decision_ts TIMESTAMP,
  challenge STRING,
  claim_id STRING,
  member_id STRING,
  agent_recommendation STRING,
  auditor_action STRING,
  evidence_json STRING
)
COMMENT 'Append-only writeback target — all challenges record agent recommendation + auditor accept/override.'
""")
print(f"  audit_decisions                     0 rows  (writeback target)")

# COMMAND ----------
# DBTITLE 1,Upload PDFs to UC Volumes

import shutil

def copy_to_volume(local_dir: str, volume: str):
    """Copy all files from local_dir into the named UC Volume."""
    src_dir = Path(SEED_DATA) / local_dir
    dst_prefix = f"/Volumes/{CATALOG}/{SCHEMA}/{volume}/"
    count = 0
    for f in sorted(src_dir.glob("*.pdf")):
        dst = dst_prefix + f.name
        # dbutils is available in Databricks notebooks
        dbutils.fs.cp(f"file:{f}", dst)
        count += 1
    print(f"  {volume:20s} {count} file(s) uploaded")

print("Uploading PDFs to Volumes...")
copy_to_volume("quick_claim/images",        "claims_inbound")
copy_to_volume("sharepoint/docs",           "policy_docs")
copy_to_volume("sharepoint/docs_archive",   "policy_archive")
# OOP policy is duplicated into oop_policy/ for C5's single-doc KA
oop_src = Path(SEED_DATA) / "sharepoint" / "docs" / "POL-BEN-2024-015_oop_accumulator_policy.pdf"
dbutils.fs.cp(f"file:{oop_src}", f"/Volumes/{CATALOG}/{SCHEMA}/oop_policy/{oop_src.name}")
print(f"  oop_policy           1 file uploaded")

# COMMAND ----------
# DBTITLE 1,Sanity check — hero claims should all be present

print("\nVerifying hero claims are loaded...")

# C1 hero — IMG00001 should be in the manifest + claim_header should match
img = spark.sql(f"SELECT image_id, claim_id, form_type FROM {CATALOG}.{SCHEMA}.quick_claim_manifest WHERE image_id IN ('IMG00001','IMG00011')").collect()
print(f"  C1 manifest rows: {len(img)} (expecting IMG00001 and IMG00011)")

# C3 hero — CHF claim CLM2024-H002 (Chen, I50.9)
chf = spark.sql(f"SELECT claim_id, primary_diagnosis, drg_code FROM {CATALOG}.{SCHEMA}.facets_claim_header WHERE claim_id = 'CLM2024-H002'").collect()
print(f"  C3 hero CLM2024-H002: {chf[0]['primary_diagnosis'] if chf else 'MISSING'} (expected I50.9)")

# C4 hero — CLM2024-H001 should have the 3 baked discrepancies (verify NPI from Facets side)
h001 = spark.sql(f"SELECT claim_id, provider_id FROM {CATALOG}.{SCHEMA}.facets_claim_header WHERE claim_id = 'CLM2024-H001'").collect()
print(f"  C4 hero CLM2024-H001 NPI: {h001[0]['provider_id'] if h001 else 'MISSING'} (expected 1234567890)")

# C5 hero — MBR002 OOP discrepancy
mbr = spark.sql(f"""
    SELECT a.member_id, a.accumulated_amount AS facets, c.accumulated_amount AS cognos
    FROM {CATALOG}.{SCHEMA}.facets_accumulators a
    JOIN {CATALOG}.{SCHEMA}.cognos_accumulator_report c
      ON a.member_id = c.member_id AND a.accumulator_type = c.benefit_type
    WHERE a.member_id = 'MBR002' AND a.accumulator_type = 'OOP'
""").collect()
if mbr:
    print(f"  C5 hero MBR002 OOP: Facets=${mbr[0]['facets']} Cognos=${mbr[0]['cognos']} (expected 5420 vs 4750)")
else:
    print(f"  C5 hero MBR002 OOP: MISSING")

# Volumes
for vol in ["claims_inbound", "policy_docs", "policy_archive", "oop_policy"]:
    n = len(dbutils.fs.ls(f"/Volumes/{CATALOG}/{SCHEMA}/{vol}/"))
    print(f"  Volume {vol:20s} {n} file(s)")

print("\n✅ Load complete. Ready for the hackathon.")

# COMMAND ----------
# DBTITLE 1,(Optional) — sample a few rows from each table to eyeball

display(spark.sql(f"SELECT * FROM {CATALOG}.{SCHEMA}.facets_claim_header LIMIT 5"))
