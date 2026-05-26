"""Industry-conformance helpers shared by all generate_c<N>_data.py scripts.

Every value the generation scripts emit MUST flow through helpers here — no string
literals for codes. Senior Excellus engineers will spot fake data instantly otherwise.

See docs/architectures/industry_schemas.md for the full standards reference.
"""

from __future__ import annotations

import random
import re

# ── NPI (CMS National Provider Identifier) ──────────────────────────────────────
# 10 digits; last digit is Luhn checksum over the 80840 prefix + first 9 digits.

def is_valid_npi(npi: str) -> bool:
    if not (len(npi) == 10 and npi.isdigit()):
        return False
    digits = [int(d) for d in "80840" + npi[:9]]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:
            total += d
        else:
            doubled = d * 2
            total += doubled if doubled < 10 else doubled - 9
    return (10 - (total % 10)) % 10 == int(npi[9])


def random_npi(rng: random.Random) -> str:
    """Generate a Luhn-valid NPI with leading digit '1' (CMS Type 1 individual range)."""
    while True:
        first9 = "1" + "".join(str(rng.randint(0, 9)) for _ in range(8))
        for last in range(10):
            candidate = first9 + str(last)
            if is_valid_npi(candidate):
                return candidate
        # extremely rare; loop again with new first9


# ── BCBS member / subscriber ID ─────────────────────────────────────────────────
# 3-alpha plan prefix + 9 numeric. 'YDD' is a fictional Excellus-style prefix.
BCBS_PLAN_PREFIX = "YDD"


def bcbs_member_id(rng: random.Random) -> str:
    return f"{BCBS_PLAN_PREFIX}{rng.randint(0, 10**9 - 1):09d}"


# ── ICD-10-CM ───────────────────────────────────────────────────────────────────
ICD10_PATTERN = re.compile(r"^[A-TV-Z][0-9][0-9A-Z](\.[0-9A-Z]{1,4})?$")


def is_valid_icd10(code: str) -> bool:
    return bool(ICD10_PATTERN.match(code))


# ── MS-DRG ↔ ICD-10 primary diagnosis alignment ────────────────────────────────
# Each DRG must logically match its primary dx chapter. A DRG 470 (knee replacement)
# with a primary dx of E11.65 (diabetes) would never appear in a real claim.
DRG_TO_DX_HINTS = {
    # MS-DRG: (description, plausible ICD-10 primary dx codes)
    470: ("Major joint replacement, lower extremity w/o MCC", ["M17.10", "M17.11", "M17.12", "M16.10", "M16.11"]),
    291: ("Heart failure & shock w/ MCC",                     ["I50.9", "I50.21", "I50.22", "I50.32", "I50.43"]),
    194: ("Simple pneumonia & pleurisy w/ CC",                ["J18.9", "J15.9", "J18.1"]),
    981: ("Extensive O.R. procedure unrelated to principal dx", ["S72.001A", "T81.4XXA"]),
    190: ("COPD w/ MCC",                                       ["J44.0", "J44.1", "J44.9"]),
}

DRG_HIGH_COST = {470, 291, 981, 190}


def random_drg(rng: random.Random) -> int:
    return rng.choice(list(DRG_TO_DX_HINTS.keys()))


def random_icd10_for_drg(rng: random.Random, drg: int) -> str:
    return rng.choice(DRG_TO_DX_HINTS[drg][1])


# ── UB-04 / CMS-1450 ───────────────────────────────────────────────────────────
# FL4 Bill Type — 4 digits (NUBC). 111 = hospital inpatient admit-thru-discharge.
UB04_BILL_TYPES = {
    "111": "Hospital inpatient (admit-thru-discharge)",
    "112": "Hospital inpatient interim — first claim",
    "117": "Hospital inpatient replacement",
    "131": "Hospital outpatient admit-thru-discharge",
    "851": "Ambulatory Surgical Center",
}

# FL17 Discharge Status — 2-digit codes. 20 = expired (deceased).
UB04_DISCHARGE_STATUS = {
    "01": "Discharged to home or self-care",
    "02": "Discharged/transferred to another short-term hospital",
    "03": "Discharged/transferred to SNF",
    "06": "Discharged/transferred to organized home health",
    "20": "Expired (deceased)",
    "30": "Still patient",
    "41": "Expired in medical facility (hospice)",
    "50": "Hospice - home",
}

# FL42 Revenue codes (NUBC). 4 digits.
UB04_REVENUE_CODES = {
    "0100": "All-inclusive room and board",
    "0110": "Room & board - private",
    "0250": "Pharmacy",
    "0260": "IV therapy",
    "0300": "Laboratory",
    "0450": "Emergency room",
    "0636": "Drugs requiring detailed coding",
    "0710": "Recovery room",
    "0960": "Professional fees - DRG",
}


def random_bill_type(rng: random.Random, claim_type: str = "UB04", inpatient: bool = True) -> str:
    if claim_type != "UB04":
        return ""  # CMS-1500 doesn't have bill type
    if inpatient:
        return "111"
    return rng.choice(["131", "851"])


def random_discharge_status(rng: random.Random, weighted: bool = True) -> str:
    if weighted:
        # Weighted toward '01' (most common).
        choices = ["01"] * 70 + ["03"] * 10 + ["06"] * 5 + ["02"] * 5 + ["30"] * 3 + ["20"] * 2 + ["50"] * 1 + ["41"] * 1
        return rng.choice(choices)
    return rng.choice(list(UB04_DISCHARGE_STATUS.keys()))


def random_revenue_codes_for_drg(rng: random.Random, drg: int, k: int = 4) -> list[str]:
    # drg is a deliberate parameter for future DRG-specific code selection;
    # for now the base+random subset suffices for all inpatient stays.
    _ = drg
    base = ["0100"]
    candidates = ["0250", "0260", "0300", "0450", "0636", "0710", "0960"]
    rng.shuffle(candidates)
    return base + candidates[: max(k - 1, 1)]


# ── CMS-1500 / HCFA-1500 ───────────────────────────────────────────────────────
# FL24B Place of Service - 2 digit codes.
CMS1500_POS_CODES = {
    "11": "Office",
    "12": "Home",
    "21": "Inpatient hospital",
    "22": "On-campus outpatient hospital",
    "23": "Emergency room hospital",
    "24": "Ambulatory Surgical Center",
    "31": "Skilled Nursing Facility",
    "81": "Independent Laboratory",
}


def random_pos(rng: random.Random, ambulatory: bool = True) -> str:
    return rng.choice(["11", "22", "24", "23"] if ambulatory else list(CMS1500_POS_CODES.keys()))


# Common CPT codes by clinical context (small curated set).
CPT_CODES = {
    "99213": "Office visit, established patient, low-to-moderate complexity",
    "99214": "Office visit, established patient, moderate complexity",
    "99281": "Emergency dept visit, low severity",
    "99284": "Emergency dept visit, high severity",
    "27447": "Total knee arthroplasty",
    "29881": "Knee arthroscopy w/ meniscectomy",
    "93000": "EKG, complete",
    "71046": "Chest x-ray, 2 views",
}


def random_cpt_codes(rng: random.Random, k: int = 2) -> list[str]:
    return rng.sample(list(CPT_CODES.keys()), k=min(k, len(CPT_CODES)))


# ── Sanity test ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    rng = random.Random(20260523)
    npi = random_npi(rng)
    print(f"NPI: {npi}  valid={is_valid_npi(npi)}")
    print(f"Member ID: {bcbs_member_id(rng)}")
    drg = random_drg(rng)
    dx = random_icd10_for_drg(rng, drg)
    print(f"DRG {drg} → primary dx {dx} (valid? {is_valid_icd10(dx)})")
    print(f"Bill type (inpatient UB-04): {random_bill_type(rng)}")
    print(f"Discharge status (weighted): {random_discharge_status(rng)}")
    print(f"Revenue codes for DRG {drg}: {random_revenue_codes_for_drg(rng, drg)}")
    print(f"POS (ambulatory): {random_pos(rng)}")
    print(f"CPT codes: {random_cpt_codes(rng, k=3)}")
