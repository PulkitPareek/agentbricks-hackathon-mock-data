"""Generate C1 (OCR / Paper Claim Packet) data augmentations.

What this fills:
1. Brennan's dangling manifest entries — IMG00003, IMG00006, IMG00010 reference PDFs that
   don't exist in his repo. We generate them as UB-04s matching the existing
   facets_claim_header rows for CLM2024-S003/S006/S010.

2. C1 architectural augmentation — 1 new CMS-1500 PDF (IMG00011) with a brand-new
   facets_claim_header row (CLM2024-G001). This is the minimum needed to exercise
   Brennan's footgun #1 ("classify first, then extract"). Without a CMS-1500 in the
   data, ai_classify always returns "ub04" and the branching is invisible.

Run:
    uv run python scripts/generate_c1_data.py

Idempotent: fixed seed; running twice produces byte-identical output (modulo PDF
producer-info bytes, which we ignore).

Writes:
- data/raw/quick_claim/images/IMG00003.pdf, IMG00006.pdf, IMG00010.pdf, IMG00011.pdf
- Updates data/raw/quick_claim/paper_claim_manifest.csv (1 new row for IMG00011)
- Updates data/raw/facets/claim_header.csv (1 new row for CLM2024-G001)
- Appends to data/provenance.csv
"""

from __future__ import annotations

import csv
import random
from datetime import date
from pathlib import Path

# Local imports (sibling files in scripts/)
import sys

sys.path.insert(0, str(Path(__file__).parent))
from _config import DATA_DIR, PROVENANCE_CSV, REPO_ROOT  # noqa: F401, E402
from _industry_validation import (  # noqa: E402
    random_npi,
    random_pos,
)
from _pdf_generators import (  # noqa: E402
    UB04Content,
    CMS1500Content,
    render_ub04,
    render_cms1500,
)


# ── Paths (derived from _config) ───────────────────────────────────────────────
IMAGES_DIR = DATA_DIR / "quick_claim" / "images"
FACETS_DIR = DATA_DIR / "facets"
PROVENANCE = PROVENANCE_CSV

# Brennan upstream pin
BRENNAN_SHA = "72cf13e7bc982fb3400fa84db1025cd544eee9b3"  # 2026-05-22

SEED = 20260523
rng = random.Random(SEED)


# ── Load existing claim_header rows we need to render PDFs for ─────────────────
def load_claim_header() -> list[dict]:
    with open(FACETS_DIR / "claim_header.csv", newline="") as f:
        return list(csv.DictReader(f))


def find_claim(rows: list[dict], claim_id: str) -> dict:
    for r in rows:
        if r["claim_id"] == claim_id:
            return r
    raise KeyError(f"claim_id {claim_id} not in claim_header.csv")


# ── UB-04 PDF generator wrapper ────────────────────────────────────────────────
PROVIDER_ADDRESSES = {
    "Strong Memorial Hospital": "601 Elmwood Ave, Rochester NY 14642",
    "Rochester General Hospital": "1425 Portland Ave, Rochester NY 14621",
    "Thompson Health": "350 Parrish St, Canandaigua NY 14424",
    "Highland Hospital": "1000 South Ave, Rochester NY 14620",
    "F.F. Thompson Hospital": "350 Parrish St, Canandaigua NY 14424",
    "Olean General Hospital": "515 Main St, Olean NY 14760",
    "United Memorial Medical Center": "127 North St, Batavia NY 14020",
    "Wilson Memorial Hospital": "33-57 Harrison St, Johnson City NY 13790",
    "Atlantic Health PPO Network": "165 Court St, Rochester NY 14647",
}


def patient_name_for_member(member_id: str) -> str:
    # Deterministic synthetic name per member_id; never leaks any real person.
    fake_names = {
        "MBR001": "Sullivan, Margaret A",
        "MBR002": "Chen, Robert J",
        "MBR003": "Garcia, Maria L",
        "MBR004": "Patel, Anil K",
        "MBR005": "Johnson, Deborah F",
        "MBR006": "O'Brien, Patrick T",
        "MBR007": "Anderson, Lisa M",
        "MBR008": "Kim, Soo Young",
        "MBR009": "Nguyen, Hoa T",
        "MBR010": "Wright, James D",
    }
    return fake_names.get(member_id, f"Doe, John ({member_id})")


def patient_address_for_member(member_id: str) -> str:
    addresses = [
        "123 Main St, Rochester NY 14620",
        "456 Park Ave, Buffalo NY 14215",
        "789 Genesee Rd, Syracuse NY 13202",
        "10 Lake Ave, Webster NY 14580",
        "55 Pine Pl, Penfield NY 14526",
        "44 Maple Ln, Greece NY 14626",
        "77 Oak Dr, Henrietta NY 14467",
        "32 Birch Ave, Pittsford NY 14534",
        "118 Cedar St, Brighton NY 14618",
        "201 Sunset Blvd, Irondequoit NY 14617",
    ]
    # Stable: derive index from member_id last digit.
    idx = int(member_id[-1]) if member_id[-1].isdigit() else 0
    return addresses[idx]


def build_ub04_from_claim_row(claim: dict) -> UB04Content:
    return UB04Content(
        provider_name=claim["provider_name"],
        provider_address=PROVIDER_ADDRESSES.get(
            claim["provider_name"], "Provider Address Unknown"
        ),
        patient_control_number=claim["claim_id"],
        bill_type="111",  # UB-04 inpatient
        federal_tax_id="16-1234567",
        service_from_date=claim["service_from_date"],
        service_to_date=claim["service_to_date"],
        patient_name=patient_name_for_member(claim["member_id"]),
        patient_address=patient_address_for_member(claim["member_id"]),
        discharge_status=claim["discharge_status"],
        occurrence_codes=[("11", claim["service_from_date"])],  # onset of symptoms
        value_codes=[("01", round(float(claim["total_allowed_amount"]) * 0.02, 2))],
        revenue_codes=["0100", "0250", "0710", "0960"],
        billing_provider_npi=claim["provider_id"],
        insured_name=patient_name_for_member(claim["member_id"]),
        member_id=claim["member_id"],
        primary_diagnosis=claim["primary_diagnosis"],
        secondary_diagnoses=[c for c in claim["secondary_diagnoses"].split("|") if c],
        drg_code=claim["drg_code"],
        procedure_code="0SRC0J9" if claim["drg_code"] == "470" else "",
        total_charges=float(claim["total_billed_amount"]),
    )


# ── Generation steps ───────────────────────────────────────────────────────────
PROVENANCE_ROWS: list[tuple[str, str, str]] = []  # (file_path, source, generator)


def fill_dangling_ub04_pdfs(claim_rows: list[dict]) -> None:
    """Generate IMG00003.pdf, IMG00006.pdf, IMG00010.pdf — referenced in the manifest
    but missing from Brennan's seed. We render them from the existing claim_header
    rows so the PDFs agree with Facets (i.e., these claims will have empty
    mismatched_fields in the C1 gold table)."""
    dangling = {"IMG00003": "CLM2024-S003", "IMG00006": "CLM2024-S006", "IMG00010": "CLM2024-S010"}
    for image_id, claim_id in dangling.items():
        path = IMAGES_DIR / f"{image_id}.pdf"
        if path.exists():
            # Skip — Brennan already shipped it (defensive; he doesn't but future-proofing)
            print(f"  - skip {image_id} (exists)")
            continue
        claim = find_claim(claim_rows, claim_id)
        content = build_ub04_from_claim_row(claim)
        render_ub04(content, path)
        print(f"  + {image_id}.pdf  ({path.stat().st_size} bytes)  → {claim_id}")
        PROVENANCE_ROWS.append(
            (f"data/raw/quick_claim/images/{image_id}.pdf", "G", "generate_c1_data.fill_dangling_ub04_pdfs")
        )


def regenerate_brennan_hero_pdfs(claim_rows: list[dict]) -> None:
    """Replace Brennan's IMG00001.pdf and IMG00002.pdf with our template-rendered versions.

    Why: Brennan's PDFs use FL labels ("FL 3b MED REC NO", "FL 60 Insured's Unique ID")
    that don't align with our ai_extract schema ("FL 60 Insured's Unique ID" maps to
    subscriber_id in his data world, not member_id). All 6 PDFs sharing the same
    template guarantees consistent ai_extract behavior in the C1 pipeline.

    The hero discrepancies (NPI mismatch, LOS overrun, accumulator gap) live in
    Facets/Care Advance/Cognos tables — NOT in the PDFs — so regenerating the
    PDFs doesn't touch the C4 or C5 hero stories.
    """
    heroes = {"IMG00001": "CLM2024-H001", "IMG00002": "CLM2024-H002"}
    for image_id, claim_id in heroes.items():
        path = IMAGES_DIR / f"{image_id}.pdf"
        claim = find_claim(claim_rows, claim_id)
        content = build_ub04_from_claim_row(claim)
        render_ub04(content, path)
        print(f"  + {image_id}.pdf REGENERATED  ({path.stat().st_size} bytes)  → {claim_id}")
        PROVENANCE_ROWS.append(
            (
                f"data/raw/quick_claim/images/{image_id}.pdf",
                "G",  # we now own this — overrides Brennan's vendored copy
                "generate_c1_data.regenerate_brennan_hero_pdfs",
            )
        )


def add_cms1500_augmentation(claim_rows: list[dict]) -> tuple[dict, dict]:
    """Add one CMS-1500 PDF + new claim_header row + new manifest row.

    Returns (new_claim_header_row, new_manifest_row).

    `claim_rows` is unused today (new MBR011 is brand-new) but accepted for symmetry
    with other generators that may key off existing members.
    """
    _ = claim_rows
    new_claim_id = "CLM2024-G001"
    new_image_id = "IMG00011"

    # Member is brand new (not in benefit_summary/accumulators — we keep it isolated
    # so this addition doesn't break the C5 accumulator hero math).
    new_member_id = "MBR011"
    new_subscriber_id = "SUB011"
    new_npi = random_npi(rng)
    primary_dx = "I10"  # essential hypertension
    secondary = ["E11.9", "E78.5"]
    service_date = "2024-08-14"

    # Build CMS-1500 PDF
    rendering_npi = new_npi
    cpts = ["99214", "93000"]  # office visit + EKG
    service_lines = [
        (service_date, random_pos(rng, ambulatory=True), cpts[0], "", 215.00, 1, rendering_npi),
        (service_date, random_pos(rng, ambulatory=True), cpts[1], "", 95.00, 1, rendering_npi),
    ]
    total = sum(line[4] for line in service_lines)
    content = CMS1500Content(
        member_id=new_member_id,
        patient_name=patient_name_for_member(new_member_id),
        patient_address="600 Elmwood Ave, Rochester NY 14642",
        diagnosis_codes=[primary_dx] + secondary,
        service_lines=service_lines,
        total_charges=total,
        rendering_provider_name="Robert Lee, MD",
        billing_provider_name="University Medical Group",
        billing_provider_npi=new_npi,
        plan_name="Atlantic Health BCBS Gold PPO",
    )
    path = IMAGES_DIR / f"{new_image_id}.pdf"
    render_cms1500(content, path)
    print(f"  + {new_image_id}.pdf  ({path.stat().st_size} bytes)  → {new_claim_id} [CMS-1500]")
    PROVENANCE_ROWS.append(
        (f"data/raw/quick_claim/images/{new_image_id}.pdf", "G", "generate_c1_data.add_cms1500_augmentation")
    )

    # Build the matching claim_header row (CMS-1500 has no DRG, no discharge_status, etc.)
    new_claim_header = {
        "claim_id": new_claim_id,
        "member_id": new_member_id,
        "subscriber_id": new_subscriber_id,
        "provider_id": new_npi,
        "provider_name": "University Medical Group",
        "claim_type": "CMS1500",
        "total_billed_amount": f"{total}",
        "total_allowed_amount": f"{round(total * 0.62, 2)}",
        "drg_code": "",  # CMS-1500 doesn't carry DRG
        "drg_days": "",
        "service_from_date": service_date,
        "service_to_date": service_date,
        "discharge_status": "",  # CMS-1500 doesn't carry discharge_status
        "primary_diagnosis": primary_dx,
        "secondary_diagnoses": "|".join(secondary),
        "micro_image_id": new_image_id,
        "processed_date": "2024-08-30",
        "claim_status": "paid",
    }

    new_manifest_row = {
        "image_id": new_image_id,
        "claim_id": new_claim_id,
        "member_id": new_member_id,
        "form_type": "CMS1500",
        "file_path": f"data/raw/quick_claim/images/{new_image_id}.pdf",
        "file_format": "PDF",
        "received_date": "2024-08-20",
    }

    return new_claim_header, new_manifest_row


def append_row_to_csv(csv_path: Path, new_row: dict) -> None:
    """Append a row to a CSV, preserving original column order. Idempotent on claim_id."""
    rows: list[dict] = []
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        for r in reader:
            rows.append(r)

    # Skip if this row (by primary key) already exists.
    pk_field = (
        "claim_id" if "claim_id" in fieldnames else "image_id" if "image_id" in fieldnames else next(iter(new_row))
    )
    if any(r[pk_field] == new_row[pk_field] for r in rows):
        print(f"  - skip append to {csv_path.name} ({pk_field}={new_row[pk_field]} exists)")
        return
    rows.append(new_row)
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"  + appended to {csv_path.name}  ({pk_field}={new_row[pk_field]})")


def write_provenance() -> None:
    """Append C1 generation provenance to data/provenance.csv (idempotent)."""
    existing: set[str] = set()
    header_needed = not PROVENANCE.exists()
    if PROVENANCE.exists():
        with open(PROVENANCE, newline="") as f:
            reader = csv.DictReader(f)
            existing = {r["file_path"] for r in reader}
    with open(PROVENANCE, "a", newline="") as f:
        fieldnames = ["file_path", "source", "generator", "generated_at"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if header_needed:
            writer.writeheader()
        today = date.today().isoformat()
        wrote_any = False
        for file_path, source, generator in PROVENANCE_ROWS:
            if file_path in existing:
                continue
            writer.writerow(
                {"file_path": file_path, "source": source, "generator": generator, "generated_at": today}
            )
            wrote_any = True
        if wrote_any:
            print(f"  + provenance.csv updated ({len(PROVENANCE_ROWS)} entries, dedup applied)")
        else:
            print("  - provenance.csv unchanged (all entries already present)")


# ── Brennan baseline provenance (one-time) ─────────────────────────────────────
def write_brennan_baseline_provenance() -> None:
    """Idempotent: record the Brennan-as-is files in provenance.csv on first run."""
    brennan_files = sorted(
        str(p.relative_to(REPO_ROOT)) for p in DATA_DIR.rglob("*") if p.is_file()
    )
    # We only want the files that came directly from Brennan's seed (not our generated ones).
    # Heuristic: files written before our PROVENANCE_ROWS additions.
    existing: set[str] = set()
    if PROVENANCE.exists():
        with open(PROVENANCE, newline="") as f:
            reader = csv.DictReader(f)
            existing = {r["file_path"] for r in reader}
    generated_by_us = {f for f, *_ in PROVENANCE_ROWS}
    header_needed = not PROVENANCE.exists()
    with open(PROVENANCE, "a", newline="") as f:
        fieldnames = ["file_path", "source", "generator", "generated_at"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if header_needed:
            writer.writeheader()
        wrote = 0
        for fp in brennan_files:
            if fp in existing or fp in generated_by_us:
                continue
            writer.writerow(
                {
                    "file_path": fp,
                    "source": "B",
                    "generator": f"vendored from btbeal-db/claims-hackathon-mock-data@{BRENNAN_SHA}",
                    "generated_at": date.today().isoformat(),
                }
            )
            wrote += 1
        if wrote:
            print(f"  + provenance.csv: {wrote} Brennan baseline files recorded")


# ── Main ───────────────────────────────────────────────────────────────────────
def main() -> None:
    print(f"Reading claim_header.csv from {FACETS_DIR}")
    claim_rows = load_claim_header()
    print(f"  loaded {len(claim_rows)} claim_header rows\n")

    print("Step 1: Fill Brennan's dangling manifest UB-04 PDFs")
    fill_dangling_ub04_pdfs(claim_rows)
    print()

    print("Step 1b: Regenerate Brennan's hero PDFs (IMG00001, IMG00002) with our template")
    regenerate_brennan_hero_pdfs(claim_rows)
    print()

    print("Step 2: Add CMS-1500 augmentation for classifier-first demo")
    new_claim_header, new_manifest_row = add_cms1500_augmentation(claim_rows)

    print("\nStep 3: Update claim_header.csv with new CMS-1500 row")
    append_row_to_csv(FACETS_DIR / "claim_header.csv", new_claim_header)

    print("\nStep 4: Update manifest.csv with new CMS-1500 row")
    append_row_to_csv(DATA_DIR / "quick_claim" / "paper_claim_manifest.csv", new_manifest_row)

    print("\nStep 5: Update provenance.csv")
    write_brennan_baseline_provenance()
    write_provenance()

    print("\nDone. data/raw/ summary:")
    img_count = sum(1 for _ in IMAGES_DIR.iterdir())
    print(f"  PDFs in data/raw/quick_claim/images/: {img_count}")
    with open(FACETS_DIR / "claim_header.csv", newline="") as f:
        n_rows = sum(1 for _ in csv.DictReader(f))
    print(f"  Rows in facets/claim_header.csv: {n_rows}")
    with open(DATA_DIR / "quick_claim" / "paper_claim_manifest.csv", newline="") as f:
        n_rows = sum(1 for _ in csv.DictReader(f))
    print(f"  Rows in quick_claim/paper_claim_manifest.csv: {n_rows}")


if __name__ == "__main__":
    main()
