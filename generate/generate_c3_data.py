"""Generate C3 (Policy Lookup & Code Interpretation) data augmentations.

What this fills:
1. 1 superseded knee-replacement policy PDF (POL-ORTHO-2023-009) - same scenario
   as Brennan's POL-ORTHO-2024-001 but the 2023 version says 5-day LOS, with
   effective_date=2023-01-01 and expiration_date=2024-09-30. This is the test for
   Brennan's footgun #4 (policy-freshness): the active KA should NEVER surface
   this older guidance. We achieve that via Volume separation (active vs archive).

2. ~15 new cms_hcc_mappings rows so the deterministic-Genie-lookup vs LLM-guessing
   trap (footgun #2) is convincing. Brennan ships 12 rows; we extend to ~30 covering
   diagnoses already in cms_icd10_hierarchy.

Outputs:
- data/raw/sharepoint/docs_archive/POL-ORTHO-2023-009_knee_replacement_prior_auth_SUPERSEDED.pdf
- Appends to data/raw/cms_public/hcc_mappings.csv
- Appends to data/provenance.csv

Run:
    uv run python scripts/generate_c3_data.py

Idempotent: skips PDFs and rows that already exist.
"""

from __future__ import annotations

import csv
import sys
from datetime import date
from pathlib import Path

from fpdf import FPDF

sys.path.insert(0, str(Path(__file__).parent))
from _config import DATA_DIR, PROVENANCE_CSV  # noqa: E402

# Brennan upstream pin (carried across all generate scripts for provenance)
BRENNAN_SHA = "72cf13e7bc982fb3400fa84db1025cd544eee9b3"

ARCHIVE_DIR = DATA_DIR / "sharepoint" / "docs_archive"
HCC_CSV = DATA_DIR / "cms_public" / "hcc_mappings.csv"

PROVENANCE_ROWS: list[tuple[str, str, str]] = []


# ── Superseded policy PDF ──────────────────────────────────────────────────────
def render_superseded_knee_policy(out: Path) -> None:
    """Render a simple text-based policy PDF mimicking Excellus policy doc style.

    Content deliberately diverges from POL-ORTHO-2024-001:
    - LOS recommendation: 5 days (current is 3 days)
    - Effective 2023-01-01, expired 2024-09-30
    - Notes 'SUPERSEDED' banner
    """
    pdf = FPDF(orientation="P", unit="mm", format="Letter")
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Banner
    pdf.set_font("helvetica", "B", 11)
    pdf.set_text_color(180, 0, 0)
    pdf.cell(0, 8, "[SUPERSEDED] DO NOT USE - see POL-ORTHO-2024-001", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(2)

    # Title
    pdf.set_font("helvetica", "B", 14)
    pdf.cell(0, 8, "Knee Replacement Prior Authorization Policy", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("helvetica", "I", 9)
    pdf.cell(0, 5, "Policy ID: POL-ORTHO-2023-009", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.cell(0, 5, "Effective: 2023-01-01    Expiration: 2024-09-30    Superseded by: POL-ORTHO-2024-001",
             new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(4)

    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 6, "Coverage and Medical Necessity", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10)
    pdf.multi_cell(0, 5,
        "Excellus BlueCross BlueShield covers elective total knee arthroplasty (CPT 27447) when the member "
        "meets established medical necessity criteria. Primary indications include: severe osteoarthritis "
        "of the knee (ICD-10 M17.10 - M17.12), severe rheumatoid arthritis with structural damage (M05, M06), "
        "and post-traumatic knee degeneration unresponsive to non-surgical management for at least six months."
    )
    pdf.ln(2)

    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 6, "Expected Length of Stay", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10)
    pdf.multi_cell(0, 5,
        "The expected inpatient length of stay for uncomplicated total knee arthroplasty is FIVE (5) DAYS. "
        "Stays beyond 5 days require medical-necessity documentation; stays of 6 or more days trigger "
        "concurrent review. Discharge home (status 01) is expected by post-op day 5."
    )
    pdf.ln(2)

    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 6, "Authorization Requirements", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10)
    pdf.multi_cell(0, 5,
        "Prior authorization must be obtained from Care Advance at least 14 days before the scheduled "
        "procedure. The authorization must specify the rendering provider NPI, the procedure code (27447 "
        "for total knee arthroplasty), the laterality (right/left/bilateral), and the expected LOS. "
        "If the provider NPI on the authorization does not match the rendering NPI on the submitted claim, "
        "the claim will be flagged for audit."
    )
    pdf.ln(2)

    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 6, "Audit Flags", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 10)
    pdf.multi_cell(0, 5,
        "Audit findings should be issued when: (1) LOS exceeds 5 days without supporting clinical "
        "documentation; (2) rendering provider NPI does not match the authorization; (3) authorization "
        "is not present or expired; (4) discharge status is inconsistent with planned post-acute care."
    )
    pdf.ln(4)

    pdf.set_font("helvetica", "I", 8)
    pdf.cell(0, 4, "[End of Policy - SUPERSEDED 2024-09-30]", new_x="LMARGIN", new_y="NEXT", align="C")

    out.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out))


# ── HCC mapping augmentations ──────────────────────────────────────────────────
# Each row: (icd10_code, hcc_category, hcc_description, raf_weight)
# Pulled from CMS-HCC 2024 V28 (public). model_year is hard-coded 2024.
HCC_AUGMENTATIONS = [
    # Diabetes complications
    ("E11.40", 18, "Diabetes with Chronic Complications", 0.302),
    ("E11.42", 18, "Diabetes with Chronic Complications", 0.302),
    ("E11.43", 18, "Diabetes with Chronic Complications", 0.302),
    ("E11.51", 18, "Diabetes with Chronic Complications", 0.302),
    ("E11.52", 18, "Diabetes with Chronic Complications", 0.302),
    ("E11.621", 18, "Diabetes with Chronic Complications", 0.302),
    ("E11.622", 18, "Diabetes with Chronic Complications", 0.302),
    # Heart failure variants (DM-COMPLEX adjacent)
    ("I50.20", 86, "Congestive Heart Failure", 0.331),
    ("I50.21", 86, "Congestive Heart Failure", 0.331),
    ("I50.22", 86, "Congestive Heart Failure", 0.331),
    ("I50.30", 86, "Congestive Heart Failure", 0.331),
    ("I50.31", 86, "Congestive Heart Failure", 0.331),
    ("I50.32", 86, "Congestive Heart Failure", 0.331),
    ("I50.40", 86, "Congestive Heart Failure", 0.331),
    ("I50.41", 86, "Congestive Heart Failure", 0.331),
    # CKD progression
    ("N18.3", 138, "Chronic Kidney Disease, Moderate (Stage 3)", 0.069),
    ("N18.4", 137, "Chronic Kidney Disease, Severe (Stage 4)", 0.289),
    ("N18.6", 136, "End Stage Renal Disease", 0.435),
    # COPD-related (DRG 190 family)
    ("J44.0", 111, "Chronic Obstructive Pulmonary Disease", 0.346),
    ("J44.9", 111, "Chronic Obstructive Pulmonary Disease", 0.346),
]


def append_hcc_rows() -> int:
    """Append augmentation rows to data/raw/cms_public/hcc_mappings.csv. Idempotent."""
    existing: set[str] = set()
    rows: list[dict] = []
    with open(HCC_CSV, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        for r in reader:
            rows.append(r)
            existing.add(r["icd10_code"])

    added = 0
    for icd10, cat, desc, weight in HCC_AUGMENTATIONS:
        if icd10 in existing:
            continue
        rows.append({
            "icd10_code": icd10,
            "hcc_category": str(cat),
            "hcc_description": desc,
            "raf_weight": str(weight),
            "model_year": "2024",
        })
        added += 1

    if added > 0:
        with open(HCC_CSV, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
    return added


def write_provenance() -> None:
    """Append C3 generation entries to data/provenance.csv (idempotent)."""
    existing: set[str] = set()
    header_needed = not PROVENANCE_CSV.exists()
    if PROVENANCE_CSV.exists():
        with open(PROVENANCE_CSV, newline="") as f:
            reader = csv.DictReader(f)
            existing = {r["file_path"] for r in reader}
    with open(PROVENANCE_CSV, "a", newline="") as f:
        fieldnames = ["file_path", "source", "generator", "generated_at"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if header_needed:
            writer.writeheader()
        wrote = 0
        for fp, src, gen in PROVENANCE_ROWS:
            if fp in existing:
                continue
            writer.writerow({"file_path": fp, "source": src, "generator": gen,
                             "generated_at": date.today().isoformat()})
            wrote += 1
        if wrote:
            print(f"  + provenance.csv: {wrote} new entries")
        else:
            print("  - provenance.csv unchanged (all entries already present)")


def main() -> None:
    print("Step 1: Generate superseded policy PDF (POL-ORTHO-2023-009)")
    pdf_path = ARCHIVE_DIR / "POL-ORTHO-2023-009_knee_replacement_prior_auth_SUPERSEDED.pdf"
    if pdf_path.exists():
        print(f"  - skip {pdf_path.name} (exists)")
    else:
        render_superseded_knee_policy(pdf_path)
        print(f"  + {pdf_path.name}  ({pdf_path.stat().st_size} bytes)")
    PROVENANCE_ROWS.append(
        (f"data/raw/sharepoint/docs_archive/{pdf_path.name}", "G", "generate_c3_data.render_superseded_knee_policy")
    )

    print("\nStep 2: Augment cms_hcc_mappings.csv with additional CMS-HCC rows")
    added = append_hcc_rows()
    print(f"  + {added} new HCC rows appended")
    if added > 0:
        PROVENANCE_ROWS.append(
            ("data/raw/cms_public/hcc_mappings.csv", "B+",
             "generate_c3_data.append_hcc_rows (extended Brennan baseline)")
        )

    print("\nStep 3: Update provenance.csv")
    write_provenance()

    # Summary
    with open(HCC_CSV, newline="") as f:
        n = sum(1 for _ in csv.DictReader(f))
    print(f"\nDone. cms_hcc_mappings.csv now has {n} rows ({n - 12} added by C3 augmentation).")
    print(f"      Superseded PDF at {pdf_path.relative_to(DATA_DIR.parent.parent)}")


if __name__ == "__main__":
    main()
