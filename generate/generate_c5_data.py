"""Generate C5 (Accumulator Audit) data augmentations.

What this fills (per docs/architectures/c5_accumulator_audit_design.md §5):

1. Add `paid_date` and `processed_date` columns to facets_claim_history so the
   wrong-date-column trap (Brennan's footgun #3) is VISIBLE in the data. Without
   alternative date columns, the trap is invisible — a team can't accidentally
   pick the wrong column because there's only one.

2. Add ~10 more Cognos accumulator rows (hitting Brennan's own POC fallback
   floor of 20-30) covering: 3 well-under-OOP-max, 4 mid-range with no
   discrepancy, 1 borderline-no-flag ($40 gap), 1 borderline-flag ($55 gap),
   1 lag-only (small $ gap but >24h timestamp lag).

3. Matching facets_accumulators rows so joins complete.

Outputs:
- Extends data/raw/facets/claim_history.csv with 2 new columns (paid_date, processed_date)
- Appends ~10 rows to data/raw/cognos/accumulator_report.csv
- Appends ~10 rows to data/raw/facets/accumulators.csv
- Appends to data/provenance.csv

Run:
    uv run python scripts/generate_c5_data.py

Idempotent.
"""

from __future__ import annotations

import csv
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _config import DATA_DIR, PROVENANCE_CSV  # noqa: E402

CLAIM_HISTORY = DATA_DIR / "facets" / "claim_history.csv"
ACCUMULATORS = DATA_DIR / "facets" / "accumulators.csv"
COGNOS = DATA_DIR / "cognos" / "accumulator_report.csv"

PROVENANCE_ROWS: list[tuple[str, str, str]] = []


# ── 1. Add paid_date / processed_date columns to claim_history ────────────────
def extend_claim_history() -> bool:
    """Add paid_date (service_from_date + 30d) and processed_date (+45d) columns
    if they don't already exist. Returns True if changes were made."""
    with open(CLAIM_HISTORY, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    if "paid_date" in fieldnames and "processed_date" in fieldnames:
        return False

    new_fieldnames = fieldnames + ["paid_date", "processed_date"]
    for r in rows:
        sfd = datetime.fromisoformat(r["service_from_date"])
        r["paid_date"] = (sfd + timedelta(days=30)).date().isoformat()
        r["processed_date"] = (sfd + timedelta(days=45)).date().isoformat()

    with open(CLAIM_HISTORY, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=new_fieldnames)
        w.writeheader()
        w.writerows(rows)
    return True


# ── 2. Add Cognos rows hitting Brennan's POC floor + edge cases ───────────────
# Each row: (member_id, member_name, plan_id, plan_year, benefit_type,
#            service_effective_date, accumulated_amount, family_accumulated_amount,
#            claim_count, last_claim_date, scenario)
#
# Brennan's seed has 10 Cognos rows. We add 10 more, designed to exercise edge
# cases. subscriber_id = "SUB" + last 3 of member_id for consistency with seed.
COGNOS_AUGMENTATIONS = [
    # well-under-OOP-max (Cognos review SHOULD NOT apply per Brennan's spec —
    # member is not within $100 of OOP max)
    ("MBR003", "GARCIA, MARIA L",  "PPO-GOLD",   2024, "OOP",        "2024-10-08",  850.0, 1200.0, 2, "2024-10-30", "well-under"),
    ("MBR004", "PATEL, ANIL K",    "HMO-SILVER", 2024, "OOP",        "2024-02-23", 1200.0, 1800.0, 3, "2024-03-07", "well-under"),
    ("MBR005", "JOHNSON, DEBORAH F","PPO-GOLD",  2024, "OOP",        "2024-05-14", 2300.0, 3100.0, 4, "2024-05-30", "well-under"),
    # mid-range, no Facets-vs-Cognos discrepancy (Cognos matches Facets exactly)
    ("MBR006", "O'BRIEN, PATRICK T","HMO-BRONZE",2024, "OOP",        "2024-04-25", 3500.0, 5400.0, 5, "2024-05-10", "mid-range-match"),
    ("MBR007", "ANDERSON, LISA M",  "PPO-GOLD",  2024, "OOP",        "2024-07-12", 4200.0, 6100.0, 6, "2024-07-26", "mid-range-match"),
    ("MBR008", "KIM, SOO YOUNG",    "HMO-SILVER",2024, "OOP",        "2024-08-30", 3800.0, 5800.0, 5, "2024-09-15", "mid-range-match"),
    ("MBR009", "NGUYEN, HOA T",     "HMO-BRONZE",2024, "OOP",        "2024-09-18", 4920.0, 7100.0, 7, "2024-10-02", "mid-range-match"),
    # borderline-no-flag — $40 difference vs Facets, should NOT flag (under $50 threshold)
    # (we also create a corresponding facets row with $4960 so the gap is exactly $40)
    ("MBR010", "WRIGHT, JAMES D",   "PPO-GOLD",  2024, "OOP",        "2024-10-06", 4920.0, 7150.0, 6, "2024-10-30", "borderline-no-flag"),
    # borderline-FLAG — $55 difference, SHOULD flag (just over $50 threshold)
    # the facets row has $4945 vs cognos $4890 = $55 gap
    ("MBR003", "GARCIA, MARIA L",   "PPO-GOLD",  2024, "deductible", "2024-10-08",  945.0, 1100.0, 3, "2024-10-30", "borderline-flag"),
    # lag-only — small $ gap (under threshold) but Cognos last_claim_date is older
    # than Facets last_updated_ts by >24h. Pipeline should still flag because of lag.
    ("MBR005", "JOHNSON, DEBORAH F","PPO-GOLD",  2024, "deductible", "2024-05-14",  900.0, 1400.0, 3, "2024-05-20", "lag-only"),  # Cognos last_claim_date = 2024-05-20, Facets last_updated = 2024-05-26 = 6 days lag
]

# Matching facets_accumulators rows for the augmentation members (where required
# for the discrepancy detection to compute correctly).
ACCUMULATORS_AUGMENTATIONS = [
    # member_id, subscriber_id, plan_id, plan_year, accumulator_type, service_effective_date,
    # accumulated_amount, family_accumulated_amount, last_updated_ts
    # Borderline-no-flag (MBR010 OOP) — Facets says $4960 vs Cognos $4920 = $40 gap
    ("MBR010", "SUB010", "PPO-GOLD",   2024, "OOP",        "2024-10-06", 4960.0, 7180.0, "2024-10-30T18:00:00Z"),
    # Borderline-FLAG (MBR003 deductible) — Facets $1000 vs Cognos $945 = $55 gap
    ("MBR003", "SUB003", "PPO-GOLD",   2024, "deductible", "2024-10-08", 1000.0, 1150.0, "2024-10-30T18:00:00Z"),
    # Lag-only (MBR005 deductible) — small gap, but Facets timestamp is 6 days after Cognos last_claim
    ("MBR005", "SUB005", "PPO-GOLD",   2024, "deductible", "2024-05-14",  920.0, 1430.0, "2024-05-26T18:00:00Z"),
]


def append_cognos_rows() -> int:
    """Augmentations OVERRIDE existing (member_id, benefit_type) rows so the
    designed edge-case scenarios actually land — the seed defaults are weaker.
    Earlier behavior skipped on conflict and silently dropped 7 of 10 rows."""
    with open(COGNOS, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    by_key = {(r["member_id"], r["benefit_type"]): r for r in rows}

    changed = 0
    for (member_id, name, plan_id, year, btype, sed_, acc, fam_acc, cnt, lcd, _scenario) in COGNOS_AUGMENTATIONS:  # noqa: ARG005
        _ = _scenario
        new_row = {
            "subscriber_id": f"SUB{member_id[-3:]}",
            "member_id": member_id, "member_name": name,
            "plan_id": plan_id, "plan_year": str(year),
            "benefit_type": btype, "service_effective_date": sed_,
            "accumulated_amount": str(acc), "family_accumulated_amount": str(fam_acc),
            "claim_count": str(cnt), "last_claim_date": lcd,
        }
        by_key[(member_id, btype)] = new_row
        changed += 1

    with open(COGNOS, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(by_key.values())
    return changed


def append_accumulators_rows() -> int:
    """Augmentations OVERRIDE existing (member_id, accumulator_type) rows. Same
    rationale as append_cognos_rows — earlier dedupe-skip silently dropped intent."""
    with open(ACCUMULATORS, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    by_key = {(r["member_id"], r["accumulator_type"]): r for r in rows}

    changed = 0
    for (member_id, subscriber_id, plan_id, year, acc_type, sed, acc, fam_acc, ts) in ACCUMULATORS_AUGMENTATIONS:
        new_row = {
            "member_id": member_id, "subscriber_id": subscriber_id,
            "plan_id": plan_id, "plan_year": str(year),
            "accumulator_type": acc_type, "service_effective_date": sed,
            "accumulated_amount": str(acc), "family_accumulated_amount": str(fam_acc),
            "last_updated_ts": ts,
        }
        by_key[(member_id, acc_type)] = new_row
        changed += 1

    with open(ACCUMULATORS, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(by_key.values())
    return changed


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
            w.writerow({"file_path": fp, "source": src, "generator": gen, "generated_at": date.today().isoformat()})
            wrote += 1
        if wrote:
            print(f"  + provenance.csv: {wrote} new entries")
        else:
            print("  - provenance.csv unchanged")


def main() -> None:
    print("Step 1: Extend claim_history.csv with paid_date / processed_date columns")
    changed = extend_claim_history()
    if changed:
        print("  + added paid_date (+30d) and processed_date (+45d) columns")
        PROVENANCE_ROWS.append(("data/raw/facets/claim_history.csv", "B+",
                                "generate_c5_data.extend_claim_history (added paid_date+processed_date for date-column trap)"))
    else:
        print("  - paid_date / processed_date already present; skipping")

    print("\nStep 2: Append augmentation rows to cognos_accumulator_report.csv")
    n = append_cognos_rows()
    print(f"  + {n} new Cognos rows appended")
    if n > 0:
        PROVENANCE_ROWS.append(("data/raw/cognos/accumulator_report.csv", "B+",
                                "generate_c5_data.append_cognos_rows (POC floor + edge cases)"))

    print("\nStep 3: Append matching accumulators rows (for joins to complete)")
    n2 = append_accumulators_rows()
    print(f"  + {n2} new accumulators rows appended")
    if n2 > 0:
        PROVENANCE_ROWS.append(("data/raw/facets/accumulators.csv", "B+",
                                "generate_c5_data.append_accumulators_rows (match cognos augmentation)"))

    print("\nStep 4: Update provenance.csv")
    write_provenance()

    with open(COGNOS, newline="") as f:
        n_cognos = sum(1 for _ in csv.DictReader(f))
    with open(ACCUMULATORS, newline="") as f:
        n_acc = sum(1 for _ in csv.DictReader(f))
    print(f"\nDone. cognos_accumulator_report.csv has {n_cognos} rows; facets_accumulators.csv has {n_acc} rows.")


if __name__ == "__main__":
    main()
