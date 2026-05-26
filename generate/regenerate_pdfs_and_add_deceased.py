"""Regenerate all 6 C1 PDFs with Christie's HD UB04 corrected FL labels +
generate IMG00020 (deceased patient, discharge_status=20).

Run AFTER scripts/_pdf_generators.py was updated with FL8/FL9/FL71/FL74 labels.

Prerequisites:
    pip install fpdf2

Run:
    python scripts/regenerate_pdfs_and_add_deceased.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from _pdf_generators import UB04Content, CMS1500Content, render_ub04, render_cms1500  # noqa: E402

IMAGES = REPO / "data" / "raw" / "quick_claim" / "images"


def main() -> None:
    print(f"Writing PDFs to {IMAGES}")

    # ── IMG00001 (Sullivan, hero clean UB-04) ────────────────────────────────
    render_ub04(UB04Content(
        provider_name="Strong Memorial Hospital",
        provider_address="601 Elmwood Ave, Rochester NY 14642",
        patient_control_number="CLM2024-H001",
        bill_type="111", federal_tax_id="16-1234567",
        service_from_date="2024-03-15", service_to_date="2024-03-19",
        patient_name="Sullivan, Margaret A",
        patient_address="123 Main St, Rochester NY 14620",
        discharge_status="01",
        occurrence_codes=[("11", "2024-03-14")],
        value_codes=[("01", 1250.00)],
        revenue_codes=["0100", "0250", "0710", "0960"],
        billing_provider_npi="1234567890",
        insured_name="Sullivan, Margaret A",
        member_id="MBR001",
        primary_diagnosis="M17.11",
        secondary_diagnoses=["E11.9", "I10", "Z96.641"],
        drg_code="470", procedure_code="0SRC0J9",
        total_charges=87500.00,
    ), IMAGES / "IMG00001.pdf")

    # ── IMG00002 (Chen, hero CHF) ────────────────────────────────────────────
    render_ub04(UB04Content(
        provider_name="Rochester General Hospital",
        provider_address="1425 Portland Ave, Rochester NY 14621",
        patient_control_number="CLM2024-H002",
        bill_type="111", federal_tax_id="16-2345678",
        service_from_date="2024-06-10", service_to_date="2024-06-17",
        patient_name="Chen, Robert J",
        patient_address="450 Park Ave, Rochester NY 14607",
        discharge_status="01",
        value_codes=[("01", 4200.00)],
        revenue_codes=["0100", "0250", "0300", "0710"],
        billing_provider_npi="2345678901",
        insured_name="Chen, Robert J",
        member_id="MBR002",
        primary_diagnosis="I50.9",
        secondary_diagnoses=["I10", "E11.65", "N18.5", "I50.43"],
        drg_code="291", procedure_code="",
        total_charges=74200.00,
    ), IMAGES / "IMG00002.pdf")

    # ── IMG00003 (S003) ──────────────────────────────────────────────────────
    render_ub04(UB04Content(
        provider_name="Strong Memorial Hospital",
        provider_address="601 Elmwood Ave, Rochester NY 14642",
        patient_control_number="CLM2024-S003",
        bill_type="111", federal_tax_id="16-1234567",
        service_from_date="2024-10-06", service_to_date="2024-10-08",
        patient_name="Patient MBR003", patient_address="Rochester NY",
        discharge_status="01",
        revenue_codes=["0100", "0250"],
        billing_provider_npi="1234567890",
        member_id="MBR003",
        primary_diagnosis="I50.9",
        secondary_diagnoses=["E11.9", "I10"],
        drg_code="470", total_charges=77001.71,
    ), IMAGES / "IMG00003.pdf")

    # ── IMG00006 (S006) ──────────────────────────────────────────────────────
    render_ub04(UB04Content(
        provider_name="Unity Hospital",
        provider_address="1555 Long Pond Rd, Rochester NY 14626",
        patient_control_number="CLM2024-S006",
        bill_type="111", federal_tax_id="16-3456789",
        service_from_date="2024-04-18", service_to_date="2024-04-25",
        patient_name="Patient MBR006", patient_address="Rochester NY",
        discharge_status="01",
        revenue_codes=["0100", "0250", "0300"],
        billing_provider_npi="3456789012",
        member_id="MBR006",
        primary_diagnosis="J44.1",
        secondary_diagnoses=["E11.9", "I10"],
        drg_code="190", total_charges=67419.28,
    ), IMAGES / "IMG00006.pdf")

    # ── IMG00010 (S010) ──────────────────────────────────────────────────────
    render_ub04(UB04Content(
        provider_name="Rochester General Hospital",
        provider_address="1425 Portland Ave, Rochester NY 14621",
        patient_control_number="CLM2024-S010",
        bill_type="111", federal_tax_id="16-2345678",
        service_from_date="2024-10-03", service_to_date="2024-10-06",
        patient_name="Patient MBR010", patient_address="Rochester NY",
        discharge_status="01",
        revenue_codes=["0100", "0250"],
        billing_provider_npi="2345678901",
        member_id="MBR010",
        primary_diagnosis="J44.1",
        secondary_diagnoses=["E11.9", "I10"],
        drg_code="603", total_charges=90952.02,
    ), IMAGES / "IMG00010.pdf")

    # ── IMG00011 (CMS-1500 — intentionally sparse for human_review demo) ────
    render_cms1500(CMS1500Content(
        member_id="MBR011",
        patient_name="Patient MBR011",
        patient_address="Rochester NY",
        diagnosis_codes=["I10", "E11.9", "E78.5"],
        service_lines=[
            ("2024-08-14", "11", "99214", "", 215.00, 1, "1846037816"),
            ("2024-08-14", "11", "93000", "", 95.00, 1, "1846037816"),
        ],
        total_charges=310.00,
        rendering_provider_name="Lee, Robert MD",
        billing_provider_name="University Medical Group",
        billing_provider_npi="1846037816",
        plan_name="Excellus BCBS Gold PPO",
    ), IMAGES / "IMG00011.pdf")

    # ── IMG00020 (NEW — Deceased patient, discharge_status=20) ───────────────
    render_ub04(UB04Content(
        provider_name="Strong Memorial Hospital",
        provider_address="601 Elmwood Ave, Rochester NY 14642",
        patient_control_number="CLM2024-D001",
        bill_type="111", federal_tax_id="16-1234567",
        service_from_date="2024-09-01", service_to_date="2024-09-07",
        patient_name="Walker, James T",
        patient_address="789 Pine St, Rochester NY 14622",
        discharge_status="20",  # EXPIRED — auditor must escalate
        occurrence_codes=[("55", "2024-09-07")],  # 55 = date of death
        value_codes=[("01", 2840.00)],
        revenue_codes=["0100", "0250", "0300", "0710"],
        billing_provider_npi="1234567890",
        insured_name="Walker, James T",
        member_id="MBR020",
        primary_diagnosis="A41.9",  # Sepsis, unspecified
        secondary_diagnoses=["I10", "N18.5", "E11.65"],
        drg_code="871",  # MS-DRG 871: Septicemia w MCC
        procedure_code="",
        total_charges=95800.00,
    ), IMAGES / "IMG00020.pdf")

    for p in sorted(IMAGES.glob("*.pdf")):
        print(f"  {p.name:18s} {p.stat().st_size} bytes")
    print(f"\nWrote {len(list(IMAGES.glob('*.pdf')))} PDFs with corrected FL labels.")
    print(f"Note IMG00020 = discharge_status=20 (deceased) — exercises C1 special-handling bonus.")


if __name__ == "__main__":
    main()
