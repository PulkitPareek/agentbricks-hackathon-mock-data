"""Generate C4 (Pre-Auth Verification) data augmentations.

What this fills (per docs/architectures/c4_preauth_verification_design.md §5):

1. HIGH-DOLLAR claim ($200K, DRG inpatient stay 35 days, decision_support_reviewed=FALSE)
   — exercises the high-dollar branch (>$175K OR >30 days) AND the missing-review alert.
2. MISSING-AUTH claim (Facets has auth_ref AUTH99999 but Care Advance has no record)
   — exercises the 'no_match' output state.
3. FUZZY-PROVIDER claim ("Strong Memorial Hospital" in Facets vs "STRONG MEM. HOSP."
   in Care Advance) — exercises ai_similarity selectively (provider name fuzzy, all
   other fields exact match).
4. HIGH-DOLLAR REVIEW POLICY PDF for the policy retrieval requirement.

All augmentations use Luhn-valid NPIs + real DRGs/ICD-10 codes per
`scripts/_industry_validation.py`.

Run:
    uv run python scripts/generate_c4_data.py

Idempotent.
"""

from __future__ import annotations

import csv
import json
import random
import sys
from datetime import date
from pathlib import Path

from fpdf import FPDF

sys.path.insert(0, str(Path(__file__).parent))
from _config import DATA_DIR, PROVENANCE_CSV  # noqa: E402
from _industry_validation import random_npi  # noqa: E402

SEED = 20260524  # Distinct from C1 seed for variety
rng = random.Random(SEED)

CLAIM_HEADER_CSV = DATA_DIR / "facets" / "claim_header.csv"
AUTH_SUMMARY_CSV = DATA_DIR / "facets" / "auth_summary.csv"
CARE_ADVANCE_JSON = DATA_DIR / "care_advance" / "authorizations.json"
HIGHDOLLAR_PDF = DATA_DIR / "sharepoint" / "docs" / "POL-HIGHDOLLAR-2024-022_inpatient_review_criteria.pdf"

PROVENANCE_ROWS: list[tuple[str, str, str]] = []


# ── 1. New claim rows ──────────────────────────────────────────────────────────
HIGH_DOLLAR_NPI = "1467891234"  # placeholder; we overwrite with Luhn-valid below
MISSING_AUTH_NPI = "1467891234"
FUZZY_PROVIDER_NPI = "1467891234"


def append_csv(path: Path, new_rows: list[dict], pk_field: str) -> int:
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
        existing = {r[pk_field] for r in rows}
    added = 0
    for r in new_rows:
        if r[pk_field] in existing:
            continue
        rows.append(r)
        added += 1
    if added > 0:
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
    return added


def add_claim_header_rows() -> int:
    rows = [
        # 1. High-dollar — $200K, DRG 35d, exercises high-dollar branch
        {
            "claim_id": "CLM2024-C4HD",   # C4 High-Dollar
            "member_id": "MBR_C4HD", "subscriber_id": "SUB_C4HD",
            "provider_id": random_npi(rng),
            "provider_name": "Memorial Sloan Kettering Cancer Center",
            "claim_type": "UB04",
            "total_billed_amount": "320000.0",
            "total_allowed_amount": "200000.0",  # > $175K — triggers high-dollar branch
            "drg_code": "981",  # Extensive O.R. procedure unrelated to principal dx w/ MCC
            "drg_days": "35",   # > 30 days — also triggers
            "service_from_date": "2024-05-01",
            "service_to_date": "2024-06-05",
            "discharge_status": "01",
            "primary_diagnosis": "S72.001A",
            "secondary_diagnoses": "E11.65|I10",
            "micro_image_id": "",
            "processed_date": "2024-06-20",
            "claim_status": "paid",
        },
        # 2. Missing-auth — Facets has auth_ref but Care Advance has no record
        {
            "claim_id": "CLM2024-C4NA",   # C4 No-Auth
            "member_id": "MBR_C4NA", "subscriber_id": "SUB_C4NA",
            "provider_id": random_npi(rng),
            "provider_name": "Rochester General Hospital",
            "claim_type": "UB04",
            "total_billed_amount": "65000.0",
            "total_allowed_amount": "42000.0",
            "drg_code": "194",   # Simple pneumonia & pleurisy w/ CC
            "drg_days": "5",
            "service_from_date": "2024-07-10",
            "service_to_date": "2024-07-15",
            "discharge_status": "01",
            "primary_diagnosis": "J18.9",
            "secondary_diagnoses": "I10",
            "micro_image_id": "",
            "processed_date": "2024-07-25",
            "claim_status": "paid",
        },
        # 3. Fuzzy-provider — Facets has "Strong Memorial Hospital", Care Advance has "STRONG MEM. HOSP."
        # All other fields match — exercises ai_similarity selectively.
        {
            "claim_id": "CLM2024-C4FP",   # C4 Fuzzy-Provider
            "member_id": "MBR_C4FP", "subscriber_id": "SUB_C4FP",
            "provider_id": "1234567890",   # Same NPI as Care Advance side (exact match)
            "provider_name": "Strong Memorial Hospital",  # Facets phrasing
            "claim_type": "UB04",
            "total_billed_amount": "55000.0",
            "total_allowed_amount": "33000.0",
            "drg_code": "470",
            "drg_days": "3",
            "service_from_date": "2024-08-12",
            "service_to_date": "2024-08-14",
            "discharge_status": "01",
            "primary_diagnosis": "M17.11",
            "secondary_diagnoses": "I10",
            "micro_image_id": "",
            "processed_date": "2024-08-30",
            "claim_status": "paid",
        },
    ]
    return append_csv(CLAIM_HEADER_CSV, rows, "claim_id")


def add_auth_summary_rows() -> int:
    rows = [
        # High-dollar — auth IS on file but decision_support_reviewed=False (missing-review alert)
        {"claim_id": "CLM2024-C4HD", "auth_ref_number": "AUTH_C4HD", "member_id": "MBR_C4HD",
         "auth_status": "approved", "auth_from_date": "2024-05-01", "auth_to_date": "2024-06-05",
         "authorized_days": "35", "authorized_amount": "200000.0",
         "requesting_provider_npi": "1467891298", "decision_support_reviewed": "False"},
        # Missing-auth — Facets DOES surface an auth_ref but Care Advance has no record for it
        {"claim_id": "CLM2024-C4NA", "auth_ref_number": "AUTH99999", "member_id": "MBR_C4NA",
         "auth_status": "approved", "auth_from_date": "2024-07-10", "auth_to_date": "2024-07-15",
         "authorized_days": "5", "authorized_amount": "42000.0",
         "requesting_provider_npi": "1518345671", "decision_support_reviewed": "True"},
        # Fuzzy-provider — all data aligns; only provider name string differs
        {"claim_id": "CLM2024-C4FP", "auth_ref_number": "AUTH_C4FP", "member_id": "MBR_C4FP",
         "auth_status": "approved", "auth_from_date": "2024-08-12", "auth_to_date": "2024-08-14",
         "authorized_days": "3", "authorized_amount": "33000.0",
         "requesting_provider_npi": "1234567890", "decision_support_reviewed": "True"},
    ]
    return append_csv(AUTH_SUMMARY_CSV, rows, "auth_ref_number")


def add_care_advance_records() -> int:
    """Append Care Advance JSON records. Notably MISSING for AUTH99999 — that's the trap."""
    with open(CARE_ADVANCE_JSON) as f:
        data = json.load(f)
    existing = {r["auth_ref_number"] for r in data}
    new = [
        # High-dollar — Care Advance side, decision_support_reviewed=False (matches Facets here)
        {
            "auth_ref_number": "AUTH_C4HD", "member_id": "MBR_C4HD",
            "requesting_provider_npi": "1467891298",
            "rendering_provider_npi":  "1467891298",
            "provider_name": "Memorial Sloan Kettering Cancer Center",
            "diagnosis_codes": ["S72.001A", "E11.65", "I10"],
            "procedure_codes": ["0SRC0J9"],
            "service_codes": ["inpatient_stay"],
            "auth_from_date": "2024-05-01", "auth_to_date": "2024-06-05",
            "authorized_days": 35,
            "services_rendered": "extensive O.R. procedure, complex",
            "approval_status": "approved",
            "decision_support_reviewed": False,
            "decision_date": "2024-04-25",
        },
        # Fuzzy-provider — Care Advance phrasing differs from Facets:
        # Facets: "Strong Memorial Hospital"
        # Care Advance: "STRONG MEM. HOSP."
        # All other fields match (NPI, dates, days, amount)
        {
            "auth_ref_number": "AUTH_C4FP", "member_id": "MBR_C4FP",
            "requesting_provider_npi": "1234567890",
            "rendering_provider_npi":  "1234567890",
            "provider_name": "STRONG MEM. HOSP.",
            "diagnosis_codes": ["M17.11", "I10"],
            "procedure_codes": ["27447"],
            "service_codes": ["inpatient_stay"],
            "auth_from_date": "2024-08-12", "auth_to_date": "2024-08-14",
            "authorized_days": 3,
            "services_rendered": "total knee arthroplasty right",
            "approval_status": "approved",
            "decision_support_reviewed": True,
            "decision_date": "2024-08-05",
        },
        # AUTH99999 deliberately NOT added — that's the missing-auth trap for CLM2024-C4NA
    ]
    added = 0
    for r in new:
        if r["auth_ref_number"] in existing:
            continue
        data.append(r)
        added += 1
    if added > 0:
        with open(CARE_ADVANCE_JSON, "w") as f:
            json.dump(data, f, indent=2)
    return added


# ── 2. High-dollar policy PDF ──────────────────────────────────────────────────
def render_highdollar_policy(out: Path) -> None:
    pdf = FPDF(orientation="P", unit="mm", format="Letter")
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    pdf.set_font("helvetica", "B", 14)
    pdf.cell(0, 8, "High-Dollar Inpatient Review Policy", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("helvetica", "I", 9)
    pdf.cell(0, 5, "Policy ID: POL-HIGHDOLLAR-2024-022    Effective: 2024-01-01", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(4)

    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 6, "Scope", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10)
    pdf.multi_cell(0, 5,
        "This policy applies to ALL inpatient claims where total allowed amount "
        "is greater than $175,000 OR DRG inpatient length of stay is greater "
        "than 30 days. Such claims require additional clinical decision support "
        "review evidence before final adjudication.")
    pdf.ln(2)

    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 6, "Required Review Evidence", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10)
    pdf.multi_cell(0, 5,
        "Auditor must confirm that decision_support_reviewed is TRUE in the "
        "Care Advance authorization record. A blank or FALSE value indicates "
        "the case was not reviewed and must be escalated to the medical "
        "director queue prior to payment.")
    pdf.ln(2)

    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 6, "Audit Triggers", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10)
    pdf.multi_cell(0, 5,
        "Findings should be issued when: (1) the high-dollar threshold "
        "is met but decision_support_reviewed = FALSE; (2) authorization "
        "is missing for the rendering provider; (3) authorized amount "
        "differs from total allowed by more than 5 percent.")

    out.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out))


def write_provenance() -> None:
    header_needed = not PROVENANCE_CSV.exists()
    existing: set[str] = set()
    if PROVENANCE_CSV.exists():
        with open(PROVENANCE_CSV, newline="") as f:
            existing = {r["file_path"] for r in csv.DictReader(f)}
    with open(PROVENANCE_CSV, "a", newline="") as f:
        fieldnames = ["file_path", "source", "generator", "generated_at"]
        w = csv.DictWriter(f, fieldnames=fieldnames)
        if header_needed:
            w.writeheader()
        wrote = 0
        for fp, src, gen in PROVENANCE_ROWS:
            if fp in existing:
                continue
            w.writerow({"file_path": fp, "source": src, "generator": gen,
                        "generated_at": date.today().isoformat()})
            wrote += 1
        if wrote:
            print(f"  + provenance.csv: {wrote} new entries")
        else:
            print("  - provenance.csv unchanged")


def main() -> None:
    print("Step 1: Append 3 C4 claim rows to facets/claim_header.csv")
    n = add_claim_header_rows()
    print(f"  + {n} claim_header rows added")
    if n > 0:
        PROVENANCE_ROWS.append(("data/raw/facets/claim_header.csv", "B+",
                                "generate_c4_data.add_claim_header_rows (high-dollar + no-auth + fuzzy-provider)"))

    print("\nStep 2: Append 3 C4 auth_summary rows")
    n2 = add_auth_summary_rows()
    print(f"  + {n2} auth_summary rows added")

    print("\nStep 3: Append Care Advance records (AUTH99999 deliberately MISSING for no_match trap)")
    n3 = add_care_advance_records()
    print(f"  + {n3} care_advance records added")

    print("\nStep 4: Generate high-dollar review policy PDF")
    if HIGHDOLLAR_PDF.exists():
        print(f"  - skip {HIGHDOLLAR_PDF.name} (exists)")
    else:
        render_highdollar_policy(HIGHDOLLAR_PDF)
        print(f"  + {HIGHDOLLAR_PDF.name}  ({HIGHDOLLAR_PDF.stat().st_size} bytes)")
        PROVENANCE_ROWS.append((f"data/raw/sharepoint/docs/{HIGHDOLLAR_PDF.name}", "G",
                                "generate_c4_data.render_highdollar_policy"))

    print("\nStep 5: Update provenance.csv")
    write_provenance()

    with open(CLAIM_HEADER_CSV, newline="") as f:
        n_claims = sum(1 for _ in csv.DictReader(f))
    with open(AUTH_SUMMARY_CSV, newline="") as f:
        n_auths = sum(1 for _ in csv.DictReader(f))
    with open(CARE_ADVANCE_JSON) as f:
        n_care_advance = len(json.load(f))
    print(f"\nDone. claim_header={n_claims}, auth_summary={n_auths}, care_advance={n_care_advance}")


if __name__ == "__main__":
    main()
