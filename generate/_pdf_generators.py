"""Synthetic UB-04 and CMS-1500 PDF generators using fpdf2.

These don't need to look photo-realistic — they need to have form-locator labels
that ai_parse_document can extract clearly. The text content (field values) is what
the C1 pipeline downstream will pick up via ai_extract.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from fpdf import FPDF


@dataclass
class UB04Content:
    """Field values for a UB-04 institutional claim PDF."""
    # FL1 — provider info
    provider_name: str
    provider_address: str
    # FL3a — patient control number
    patient_control_number: str
    # FL4 — bill type (4 digits)
    bill_type: str
    # FL5 — federal tax ID
    federal_tax_id: str = "XX-XXXXXXX"
    # FL6 — statement covers period (from-to)
    service_from_date: str = ""
    service_to_date: str = ""
    # FL8 — patient name
    patient_name: str = ""
    # FL9 — patient address
    patient_address: str = ""
    # FL17 — discharge status (2 digits)
    discharge_status: str = "01"
    # FL31-34 — occurrence codes (2-digit + date pairs); free text for now
    occurrence_codes: list[tuple[str, str]] = field(default_factory=list)
    # FL39-41 — value codes (2-digit + amount pairs)
    value_codes: list[tuple[str, float]] = field(default_factory=list)
    # FL42 — revenue codes (4-digit)
    revenue_codes: list[str] = field(default_factory=list)
    # FL56 — billing provider NPI (10 digits)
    billing_provider_npi: str = ""
    # FL58 — insured's name (often same as patient)
    insured_name: str = ""
    # FL60 — insured's unique ID (member ID)
    member_id: str = ""
    # FL66 — diagnosis qualifier ("ICD-10")
    # FL67 — principal diagnosis (ICD-10)
    primary_diagnosis: str = ""
    # FL67A-Q — secondary diagnoses
    secondary_diagnoses: list[str] = field(default_factory=list)
    # FL71 — Prospective Payment System (PPS) / MS-DRG code
    drg_code: str = ""
    # FL74 — Principal Procedure Code (ICD-10-PCS)
    procedure_code: str = ""
    # Footer line — total charges
    total_charges: float = 0.0


@dataclass
class CMS1500Content:
    """Field values for a CMS-1500 / HCFA-1500 professional claim PDF."""
    # FL1a — insured's ID number (member ID)
    member_id: str
    # FL2 — patient name
    patient_name: str
    # FL5 — patient address
    patient_address: str
    # FL21 — diagnosis pointers (up to 12 ICD-10)
    diagnosis_codes: list[str]
    # FL24A-J — service line rows; each = (date_of_service, place_of_service, cpt, modifier, charge, units, rendering_npi)
    service_lines: list[tuple[str, str, str, str, float, int, str]]
    # FL25 — federal tax ID
    federal_tax_id: str = "XX-XXXXXXX"
    # FL28 — total charge
    total_charges: float = 0.0
    # FL31 — physician signature (free text)
    rendering_provider_name: str = ""
    # FL33 — billing provider info
    billing_provider_name: str = ""
    billing_provider_npi: str = ""
    # FL11a/b/c — insurance group / plan info
    plan_name: str = ""


def _pdf_setup(title: str) -> FPDF:
    pdf = FPDF(orientation="P", unit="mm", format="Letter")
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_title(title)
    return pdf


def render_ub04(c: UB04Content, out_path: Path) -> None:
    """Render a UB-04-style PDF with explicit FL labels so ai_parse_document sees the layout."""
    pdf = _pdf_setup(f"UB-04 — {c.patient_control_number}")
    pdf.set_font("helvetica", "B", 12)
    pdf.cell(0, 8, "UB-04 / CMS-1450 Institutional Claim Form", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("helvetica", "", 9)
    pdf.ln(2)

    def kv(label: str, value: str, ln: bool = True) -> None:
        pdf.set_font("helvetica", "B", 9)
        pdf.cell(50, 5, label, border=0)
        pdf.set_font("helvetica", "", 9)
        if ln:
            pdf.cell(0, 5, value, new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.cell(80, 5, value, border=0)

    kv("FL1 Provider Name:", c.provider_name)
    kv("FL1 Provider Address:", c.provider_address)
    kv("FL3a Patient Control #:", c.patient_control_number)
    kv("FL4 Type of Bill:", c.bill_type)
    kv("FL5 Federal Tax ID:", c.federal_tax_id)
    kv("FL6 Statement Covers Period:", f"From {c.service_from_date}  Through {c.service_to_date}")
    kv("FL8 Patient Name:", c.patient_name)
    kv("FL9 Patient Address:", c.patient_address)
    kv("FL17 Patient Discharge Status:", c.discharge_status)

    if c.occurrence_codes:
        pdf.ln(2)
        pdf.set_font("helvetica", "B", 9)
        pdf.cell(0, 5, "FL31-34 Occurrence Codes:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("helvetica", "", 9)
        for code, date in c.occurrence_codes:
            pdf.cell(0, 5, f"  {code}  {date}", new_x="LMARGIN", new_y="NEXT")

    if c.value_codes:
        pdf.ln(2)
        pdf.set_font("helvetica", "B", 9)
        pdf.cell(0, 5, "FL39-41 Value Codes:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("helvetica", "", 9)
        for code, amount in c.value_codes:
            pdf.cell(0, 5, f"  {code}  ${amount:,.2f}", new_x="LMARGIN", new_y="NEXT")

    if c.revenue_codes:
        pdf.ln(2)
        pdf.set_font("helvetica", "B", 9)
        pdf.cell(0, 5, "FL42 Revenue Codes:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("helvetica", "", 9)
        pdf.cell(0, 5, ", ".join(c.revenue_codes), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(2)
    kv("FL56 Billing Provider NPI:", c.billing_provider_npi)
    kv("FL58 Insured's Name:", c.insured_name or c.patient_name)
    kv("FL60 Insured's Unique ID:", c.member_id)
    kv("FL66 Diagnosis Qualifier:", "ICD-10")
    kv("FL67 Principal Diagnosis:", c.primary_diagnosis)
    if c.secondary_diagnoses:
        kv("FL67A-Q Secondary Diagnoses:", " | ".join(c.secondary_diagnoses))
    kv("FL71 PPS / MS-DRG Code:", c.drg_code)
    if c.procedure_code:
        kv("FL74 Principal Procedure (ICD-10-PCS):", c.procedure_code)

    pdf.ln(4)
    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 6, f"Total Charges: ${c.total_charges:,.2f}", new_x="LMARGIN", new_y="NEXT")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out_path))


def render_cms1500(c: CMS1500Content, out_path: Path) -> None:
    """Render a CMS-1500-style PDF with explicit FL labels."""
    pdf = _pdf_setup(f"CMS-1500 — {c.member_id}")
    pdf.set_font("helvetica", "B", 12)
    pdf.cell(0, 8, "CMS-1500 / HCFA-1500 Professional Claim Form", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("helvetica", "", 9)
    pdf.ln(2)

    def kv(label: str, value: str) -> None:
        pdf.set_font("helvetica", "B", 9)
        pdf.cell(50, 5, label)
        pdf.set_font("helvetica", "", 9)
        pdf.cell(0, 5, value, new_x="LMARGIN", new_y="NEXT")

    kv("FL1a Insured's ID Number:", c.member_id)
    kv("FL2 Patient Name:", c.patient_name)
    kv("FL5 Patient Address:", c.patient_address)
    kv("FL11 Insurance Plan:", c.plan_name)
    kv("FL21 Diagnosis Codes (ICD-10):", " | ".join(c.diagnosis_codes))

    pdf.ln(2)
    pdf.set_font("helvetica", "B", 9)
    pdf.cell(0, 5, "FL24 Service Lines:", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "B", 8)
    cols = ("Date", "POS", "CPT", "Mod", "Charge", "Units", "Rendering NPI")
    widths = (24, 12, 16, 12, 22, 12, 36)
    for col, w in zip(cols, widths):
        pdf.cell(w, 5, col, border=1)
    pdf.ln()
    pdf.set_font("helvetica", "", 8)
    for date, pos, cpt, mod, charge, units, rendering_npi in c.service_lines:
        for value, w in zip(
            (date, pos, cpt, mod, f"${charge:,.2f}", str(units), rendering_npi),
            widths,
        ):
            pdf.cell(w, 5, value, border=1)
        pdf.ln()

    pdf.ln(2)
    kv("FL25 Federal Tax ID:", c.federal_tax_id)
    kv("FL28 Total Charges:", f"${c.total_charges:,.2f}")
    kv("FL31 Physician Signature:", c.rendering_provider_name)
    kv("FL33 Billing Provider:", c.billing_provider_name)
    kv("FL33a Billing Provider NPI:", c.billing_provider_npi)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out_path))


if __name__ == "__main__":
    # Sanity check — generate one of each into /tmp
    rng_seed = 20260523
    ub04_sample = UB04Content(
        provider_name="Strong Memorial Hospital",
        provider_address="601 Elmwood Ave, Rochester NY 14642",
        patient_control_number="CLM2024-TEST",
        bill_type="111",
        federal_tax_id="16-1234567",
        service_from_date="2024-03-15",
        service_to_date="2024-03-19",
        patient_name="Sullivan, Margaret A",
        patient_address="123 Main St, Rochester NY 14620",
        discharge_status="01",
        occurrence_codes=[("11", "2024-03-14")],
        value_codes=[("01", 1250.00)],
        revenue_codes=["0100", "0250", "0710", "0960"],
        billing_provider_npi="1234567893",
        insured_name="Sullivan, Margaret A",
        member_id="MBR001",
        primary_diagnosis="M17.11",
        secondary_diagnoses=["E11.9", "I10", "Z96.641"],
        drg_code="470",
        procedure_code="0SRC0J9",
        total_charges=87500.00,
    )
    render_ub04(ub04_sample, Path("/tmp/ub04_sample.pdf"))
    print(f"Wrote /tmp/ub04_sample.pdf  ({Path('/tmp/ub04_sample.pdf').stat().st_size} bytes)")

    cms1500_sample = CMS1500Content(
        member_id="MBR003",
        patient_name="Smith, John",
        patient_address="456 Oak Rd, Buffalo NY 14215",
        diagnosis_codes=["I10", "E11.9"],
        service_lines=[
            ("2024-04-12", "11", "99214", "", 215.00, 1, "1234567893"),
            ("2024-04-12", "11", "93000", "", 95.00, 1, "1234567893"),
        ],
        total_charges=310.00,
        rendering_provider_name="Robert Lee, MD",
        billing_provider_name="University Medical Group",
        billing_provider_npi="1234567893",
        plan_name="Excellus BCBS Gold PPO",
    )
    render_cms1500(cms1500_sample, Path("/tmp/cms1500_sample.pdf"))
    print(f"Wrote /tmp/cms1500_sample.pdf  ({Path('/tmp/cms1500_sample.pdf').stat().st_size} bytes)")
