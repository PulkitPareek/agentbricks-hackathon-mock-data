"""Centralized configuration for all Excellus hackathon scripts.

Two layers:

1. WORKSPACE LAYER — values that change per Databricks workspace / engagement.
   Override via environment variables. The defaults below target Pulkit's dev
   workspace (`fe-vm-hls-amer`, catalog `ppareek`). To run against another
   workspace, set the env vars before invoking any script.

   | Env var                  | Default              | Meaning                              |
   |--------------------------|----------------------|--------------------------------------|
   | DBX_PROFILE              | DEFAULT              | ~/.databrickscfg profile name        |
   | DBX_CATALOG              | ppareek              | UC catalog for the master schema     |
   | DBX_MASTER_SCHEMA        | excellus_master      | Schema for the reference solutions   |
   | DBX_WAREHOUSE_NAME       | Shared SQL Warehouse | Preferred SQL warehouse (by name)    |
   | DBX_WAREHOUSE_FALLBACKS  | Serverless Starter Warehouse,HLS AMER SQL Warehouse | comma-separated fallback warehouse names |

2. PROJECT LAYER — values that are constant across workspaces (table names,
   Volume names, file paths). Defined as module constants. Don't override these
   unless you're forking the data design.

Usage:
    from _config import CATALOG, MASTER_SCHEMA, get_workspace_client

    ws = get_workspace_client()
    print(f"Using {CATALOG}.{MASTER_SCHEMA}")
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Iterable

from databricks.sdk import WorkspaceClient
from databricks.sdk.credentials_provider import CredentialsStrategy


# ── 1. Workspace layer (env-overridable) ───────────────────────────────────────
PROFILE: str = os.environ.get("DBX_PROFILE", "DEFAULT")
CATALOG: str = os.environ.get("DBX_CATALOG", "ppareek")
# Master schema = shared SEED data (Brennan's facets_*, cms_*, cognos_*, care_advance_*,
# quick_claim_manifest). Read-only inputs for every challenge.
MASTER_SCHEMA: str = os.environ.get("DBX_MASTER_SCHEMA", "excellus_master")
# Per-challenge schemas = isolated OUTPUTS for our reference solutions.
# Each team gets a similarly-named schema during hackathon (with a team prefix).
CHALLENGE_SCHEMAS: dict[str, str] = {
    "c1": os.environ.get("DBX_C1_SCHEMA", "c1_ocr_paper_claims"),
    "c3": os.environ.get("DBX_C3_SCHEMA", "c3_policy_lookup"),
    "c4": os.environ.get("DBX_C4_SCHEMA", "c4_preauth_verification"),
    "c5": os.environ.get("DBX_C5_SCHEMA", "c5_accumulator_audit"),
}
WAREHOUSE_NAME: str = os.environ.get("DBX_WAREHOUSE_NAME", "Shared SQL Warehouse")
WAREHOUSE_FALLBACKS: tuple[str, ...] = tuple(
    s.strip()
    for s in os.environ.get(
        "DBX_WAREHOUSE_FALLBACKS",
        "Serverless Starter Warehouse,HLS AMER SQL Warehouse",
    ).split(",")
    if s.strip()
)

# Iteration discipline — sample a subset of input rows for fast iteration.
# Set DBX_SAMPLE_ONLY=true to run pipelines on a small sample (controlled by SAMPLE_IMAGE_IDS).
SAMPLE_ONLY: bool = os.environ.get("DBX_SAMPLE_ONLY", "false").lower() in ("true", "1", "yes")
# Default sample: hero claims — small enough to iterate in <1 min of AI Functions cost,
# large enough to exercise both form types (UB-04 hero + can add CMS-1500 by env override).
SAMPLE_IMAGE_IDS: tuple[str, ...] = tuple(
    s.strip()
    for s in os.environ.get("DBX_SAMPLE_IMAGE_IDS", "IMG00001,IMG00011").split(",")
    if s.strip()
)


# ── 2. Project layer (constants — same in every workspace) ─────────────────────
REPO_ROOT: Path = Path(__file__).resolve().parents[1]
DATA_DIR: Path = REPO_ROOT / "data" / "raw"
PROVENANCE_CSV: Path = REPO_ROOT / "data" / "provenance.csv"

# UC Volume names within the master schema.
VOLUMES: dict[str, str] = {
    "claims_inbound":   "Paper claim PDFs (UB-04 / CMS-1500)",
    "policy_docs":      "Active SharePoint policy PDFs (KA grounding source for C3)",
    "policy_archive":   "Superseded policy PDFs (excluded from active KA)",
    "audit_summaries":  "Per-claim Markdown audit summaries (KA grounding for C1)",
    "oop_policy":       "OOP accumulator policy PDF (KA grounding for C5)",
    "staging":          "Transient — staged CSV/JSON for Delta loads",
}

# Delta table definitions: table_name → source_file_relative + format.
TABLES: dict[str, dict[str, str]] = {
    "facets_claim_header":         {"src": "facets/claim_header.csv",          "format": "csv"},
    "facets_auth_summary":         {"src": "facets/auth_summary.csv",          "format": "csv"},
    "facets_benefit_summary":      {"src": "facets/benefit_summary.csv",       "format": "csv"},
    "facets_accumulators":         {"src": "facets/accumulators.csv",          "format": "csv"},
    "facets_claim_history":        {"src": "facets/claim_history.csv",         "format": "csv"},
    "care_advance_authorizations": {"src": "care_advance/authorizations.json", "format": "json"},
    "cognos_accumulator_report":   {"src": "cognos/accumulator_report.csv",    "format": "csv"},
    "cms_icd10_hierarchy":         {"src": "cms_public/icd10_hierarchy.csv",   "format": "csv"},
    "cms_hcc_mappings":            {"src": "cms_public/hcc_mappings.csv",      "format": "csv"},
    "cms_ccs_categories":          {"src": "cms_public/ccs_categories.csv",    "format": "csv"},
    "quick_claim_manifest":        {"src": "quick_claim/paper_claim_manifest.csv", "format": "csv"},
}

# Hero claim IDs — threaded through all four challenges.
HERO_CLAIM_H001 = "CLM2024-H001"  # Sullivan — NPI/LOS/amount discrepancy (C4)
HERO_CLAIM_H002 = "CLM2024-H002"  # Chen — accumulator OOP discrepancy (C5)
HERO_MEMBER_H001 = "MBR001"
HERO_MEMBER_H002 = "MBR002"
HERO_IMAGE_H001 = "IMG00001"
HERO_IMAGE_H002 = "IMG00002"


# ── 3. Auth + WorkspaceClient factory ──────────────────────────────────────────
class _CliTokenStrategy(CredentialsStrategy):
    """Per-request token fetch via `databricks --profile <P> auth token`.

    Works around the SDK's ambiguity when ~/.databrickscfg has multiple profiles
    pointing at the same host. The CLI handles OAuth refresh transparently so
    long-running scripts (e.g. multi-minute ai_extract pipelines) don't have
    tokens expire mid-flight.
    """

    def __init__(self, profile: str):
        self._profile = profile

    def auth_type(self) -> str:
        return "cli-token-explicit-profile"

    def __call__(self, cfg):  # noqa: ARG002
        def header_factory():
            res = subprocess.run(
                ["databricks", "--profile", self._profile, "auth", "token"],
                capture_output=True, text=True, check=True,
            )
            token = json.loads(res.stdout)["access_token"]
            return {"Authorization": f"Bearer {token}"}
        return header_factory


def get_workspace_client(profile: str | None = None) -> WorkspaceClient:
    """Build a WorkspaceClient that refreshes its token on every API call.

    `profile` defaults to the module-level PROFILE (which reads DBX_PROFILE env).
    """
    p = profile or PROFILE
    host_info = subprocess.run(
        ["databricks", "--profile", p, "auth", "describe", "--output", "json"],
        capture_output=True, text=True, check=True,
    )
    host_url = json.loads(host_info.stdout)["details"]["host"]
    return WorkspaceClient(host=host_url, credentials_strategy=_CliTokenStrategy(p))


def pick_warehouse_id(ws: WorkspaceClient, names: Iterable[str] | None = None) -> str:
    """Find a SQL warehouse to use; start it if not running. Returns warehouse_id."""
    preferences = tuple(names) if names is not None else (WAREHOUSE_NAME, *WAREHOUSE_FALLBACKS)
    by_name = {w.name: w for w in ws.warehouses.list()}
    chosen = None
    for pref in preferences:
        if pref in by_name:
            chosen = by_name[pref]
            break
    if not chosen and by_name:
        chosen = next(iter(by_name.values()))
    if not chosen:
        raise RuntimeError("No SQL warehouses available in this workspace.")
    if chosen.state.value != "RUNNING":
        ws.warehouses.start_and_wait(chosen.id)
    return chosen.id


def vol_path(volume: str, *subpaths: str) -> str:
    """Build a /Volumes/<catalog>/<schema>/<volume>/<...> path."""
    parts = (CATALOG, MASTER_SCHEMA, volume, *subpaths)
    return "/Volumes/" + "/".join(parts)


def tbl(name: str) -> str:
    """Fully-qualified Delta table name in the master (shared seed) schema."""
    return f"{CATALOG}.{MASTER_SCHEMA}.{name}"


def chal_tbl(challenge_key: str, name: str) -> str:
    """Fully-qualified Delta table name in the per-challenge schema.

    >>> chal_tbl("c1", "bronze_paper_claims")
    'ppareek.c1_ocr_paper_claims.bronze_paper_claims'
    """
    return f"{CATALOG}.{CHALLENGE_SCHEMAS[challenge_key]}.{name}"


def chal_vol_path(challenge_key: str, volume: str, *subpaths: str) -> str:
    """Per-challenge UC Volume path."""
    schema = CHALLENGE_SCHEMAS[challenge_key]
    parts = (CATALOG, schema, volume, *subpaths)
    return "/Volumes/" + "/".join(parts)


# ── Sanity check ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Workspace config (env-overridable):")
    print(f"  DBX_PROFILE         = {PROFILE}")
    print(f"  DBX_CATALOG         = {CATALOG}")
    print(f"  DBX_MASTER_SCHEMA   = {MASTER_SCHEMA}")
    print(f"  DBX_WAREHOUSE_NAME  = {WAREHOUSE_NAME}")
    print(f"  DBX_WAREHOUSE_FALLBACKS = {WAREHOUSE_FALLBACKS}")
    print(f"  DBX_SAMPLE_ONLY     = {SAMPLE_ONLY}")
    print(f"  DBX_SAMPLE_IMAGE_IDS = {SAMPLE_IMAGE_IDS}")
    print(f"\nProject constants:")
    print(f"  REPO_ROOT = {REPO_ROOT}")
    print(f"  DATA_DIR  = {DATA_DIR}")
    print(f"  VOLUMES   = {list(VOLUMES.keys())}")
    print(f"  TABLES    = {list(TABLES.keys())}")
    print(f"  hero claims: {HERO_CLAIM_H001} (Sullivan), {HERO_CLAIM_H002} (Chen)")
    print(f"\nDerived helpers:")
    print(f"  vol_path('claims_inbound', 'IMG00001.pdf') = {vol_path('claims_inbound', 'IMG00001.pdf')}")
    print(f"  tbl('facets_claim_header') = {tbl('facets_claim_header')}")
    print(f"  chal_tbl('c1', 'bronze_paper_claims') = {chal_tbl('c1', 'bronze_paper_claims')}")
    print(f"  chal_vol_path('c1', 'audit_summaries') = {chal_vol_path('c1', 'audit_summaries')}")
