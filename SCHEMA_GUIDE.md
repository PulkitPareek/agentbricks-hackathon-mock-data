# Schema Guide

Full walkthrough of every table and Volume the setup notebook creates. Use this alongside `setup/load_mock_data.py` (the loader) and the challenge briefs (the per-challenge ask).

---

## Facets — claims-admin system

### `claim_header`
The primary claim record. One row per claim; `claim_id` is the pivot.

| Column | Type | Notes |
|---|---|---|
| `claim_id` | STRING | Primary key (e.g., `CLM2024-H001`) |
| `member_id` | STRING | FK to benefit_summary, accumulators |
| `subscriber_id` | STRING | Family-level grouping |
| `provider_id` | STRING | 10-digit Luhn-valid NPI |
| `provider_name` | STRING | Billing provider name (may not match Care Advance exactly — fuzzy by design) |
| `claim_type` | STRING | `UB04` (institutional) or `CMS1500` (professional) |
| `total_billed_amount` | DOUBLE | Provider's billed charges |
| `total_allowed_amount` | DOUBLE | Health-plan-allowed amount after pricing |
| `drg_code` | STRING | MS-DRG (UB-04 only); 3 digits |
| `drg_days` | INT | Length of stay (UB-04 only) |
| `service_from_date` | DATE | First service date; **use this for 90-day lookback (Challenge 5)** |
| `service_to_date` | DATE | Last service date |
| `discharge_status` | STRING | UB-04 FL17; **`'20'` indicates the member is deceased** |
| `primary_diagnosis` | STRING | Principal ICD-10 |
| `secondary_diagnoses` | STRING | Pipe-delimited ICD-10 list |
| `micro_image_id` | STRING | FK to `quick_claim_manifest.image_id` |
| `processed_date` | DATE | When the claim was processed in audit system |
| `claim_status` | STRING | `paid`, `pending`, etc. |

### `auth_summary`
What Facets surfaces about an authorization. **Not always correct** — see the C4 challenge brief.

| Column | Type | Notes |
|---|---|---|
| `claim_id` | STRING | FK to claim_header |
| `auth_ref_number` | STRING | The reference to look up in Care Advance |
| `auth_status` | STRING | `approved`, `pending`, `denied` |
| `auth_from_date` | DATE | Authorization start date |
| `auth_to_date` | DATE | Authorization end date |
| `authorized_days` | INT | Days the auth covers |
| `authorized_amount` | DOUBLE | Dollar amount the auth covers |
| `requesting_provider_npi` | STRING | 10-digit Luhn NPI |

### `benefit_summary`
Per-member benefit details.

| Column | Type | Notes |
|---|---|---|
| `member_id` | STRING | Primary key |
| `plan_id` | STRING | e.g., `HMO-SILVER`, `PPO-GOLD` |
| `plan_year` | INT | e.g., 2024 |
| `copay_amount` | DOUBLE | Per-visit copay |
| `coinsurance_pct` | DOUBLE | Post-deductible coinsurance |
| `oop_max_individual` | DOUBLE | Individual OOP cap |
| `oop_max_family` | DOUBLE | Family OOP cap |
| `deductible_individual` | DOUBLE | Individual deductible |
| `deductible_family` | DOUBLE | Family deductible |
| `benefit_effective_date` | DATE | When the plan became active |

### `accumulators`
YTD accumulated dollars per member per accumulator type. **Compare against `cognos_accumulator_report` for Challenge 5.**

| Column | Type | Notes |
|---|---|---|
| `member_id` | STRING |  |
| `subscriber_id` | STRING |  |
| `plan_id` | STRING |  |
| `plan_year` | INT |  |
| `accumulator_type` | STRING | `OOP`, `deductible`, `copay` |
| `service_effective_date` | DATE | Last service date that contributed |
| `accumulated_amount` | DOUBLE | YTD individual amount |
| `family_accumulated_amount` | DOUBLE | YTD family amount |
| `last_updated_ts` | TIMESTAMP | When Facets last refreshed this row |

### `claim_history`
Prior claims for the 90-day single-confinement lookback (Challenge 5).

| Column | Type | Notes |
|---|---|---|
| `member_id` | STRING |  |
| `claim_id` | STRING |  |
| `service_from_date` | DATE | **Use this for the 90-day window** |
| `service_to_date` | DATE |  |
| `paid_date` | DATE | Date Facets paid — **NOT for the lookback** |
| `processed_date` | DATE | Date audit system processed — **NOT for the lookback** |
| `claim_type` | STRING | `UB04` (institutional), `CMS1500` (professional), `pharmacy` (exclude from institutional lookback) |
| `allowed_amount` | DOUBLE |  |
| `paid_amount` | DOUBLE |  |
| `provider_id` | STRING |  |

---

## Care Advance — pre-authorization source of truth

### `care_advance_authorizations` (loaded from `authorizations.json`)
The authoritative auth record. **Treat this as the source of truth when Facets says something different.**

| Column | Type | Notes |
|---|---|---|
| `auth_ref_number` | STRING | Primary key |
| `member_id` | STRING |  |
| `requesting_provider_npi` | STRING | 10-digit Luhn |
| `rendering_provider_npi` | STRING | 10-digit Luhn — **frequently the field that mismatches Facets** |
| `provider_name` | STRING | Use `ai_similarity` for fuzzy match against Facets `provider_name` |
| `diagnosis_codes` | ARRAY<STRING> | ICD-10 list |
| `procedure_codes` | ARRAY<STRING> | CPT/HCPCS list |
| `service_codes` | ARRAY<STRING> | Internal service codes |
| `auth_from_date` | DATE | Auth period start |
| `auth_to_date` | DATE | Auth period end |
| `authorized_days` | INT | Days authorized — compare to `claim_header.drg_days` |
| `services_rendered` | STRING | Free text |
| `approval_status` | STRING | `approved`, `denied` |
| `decision_support_reviewed` | BOOLEAN | **TRUE for claims > $175K or DRG-days > 30; FALSE means the review was not completed (compliance flag)** |
| `decision_date` | DATE |  |

---

## Cognos — BI / reporting view

### `cognos_accumulator_report`
Cognos's view of accumulator amounts. **Lags Facets by up to 24 hours.**

| Column | Type | Notes |
|---|---|---|
| `subscriber_id` | STRING |  |
| `member_id` | STRING |  |
| `member_name` | STRING |  |
| `plan_id` | STRING |  |
| `plan_year` | INT |  |
| `benefit_type` | STRING | Same as Facets `accumulator_type` |
| `service_effective_date` | DATE |  |
| `accumulated_amount` | DOUBLE | May differ from Facets |
| `family_accumulated_amount` | DOUBLE |  |
| `claim_count` | INT | Number of claims contributing |
| `last_claim_date` | DATE | Most recent claim Cognos has seen |

---

## CMS public reference

### `cms_icd10_hierarchy`
ICD-10-CM codes with category and chapter (CMS FY 2024 release).

### `cms_hcc_mappings`
ICD-10 → HCC category + RAF weight. **Use this as a deterministic SQL lookup for Challenge 3 — don't ask the LLM which HCC a code belongs to.**

### `cms_ccs_categories`
ICD-10 → AHRQ CCSR groupings. Same principle — query, don't guess.

---

## Quick Claim — paper-claim intake

### `quick_claim_manifest`
Registry of received paper-claim images.

| Column | Type | Notes |
|---|---|---|
| `image_id` | STRING | Primary key (e.g., `IMG00001`) |
| `claim_id` | STRING | FK to `claim_header.claim_id` |
| `file_path` | STRING | Volume URI to the PDF |
| `form_type` | STRING | Brennan's hint at the form; you can verify with `ai_classify` |
| `received_date` | DATE | When the paper landed |

### Volume `claims_inbound/`
6 PDFs total:
- **IMG00001** — UB-04 (clean Sullivan claim — the hero auto-pass)
- **IMG00002** — UB-04 (Chen CHF inpatient — referenced in C3)
- **IMG00003, IMG00006, IMG00010** — UB-04s for additional manifest entries
- **IMG00011** — CMS-1500 (the only non-UB-04; exercises the classifier-first pattern)

---

## SharePoint — policy reference

### Volume `policy_docs/` (active)
4 PDFs:
- **POL-CARD-2024-008** — Heart failure admission criteria (cited by Challenge 3 hero)
- **POL-ORTHO-2024-001** — Knee replacement prior-auth criteria
- **POL-BEN-2024-015** — OOP accumulator policy (cited by Challenge 5)
- **POL-HIGHDOLLAR-2024-022** — Inpatient high-dollar review criteria (cited by Challenge 4 bonus)

### Volume `policy_archive/` (superseded)
1 PDF:
- **POL-ORTHO-2023-009** — superseded version of the knee replacement policy. **Keep OUT of the KA grounding.** Tests whether a team's policy retrieval correctly excludes archived docs.

### Volume `oop_policy/`
- **POL-BEN-2024-015** (duplicated here for Challenge 5's single-doc KA)

---

## Built-in discrepancies (for testing your solution)

These are *intentional* — they're what makes the challenges interesting. Use them to validate your pipeline produces the right answer.

| Discrepancy | Where it lives | Who cares |
|---|---|---|
| **NPI mismatch** between Facets and Care Advance for `CLM2024-H001` | `auth_summary` vs `care_advance_authorizations` | C4 |
| **LOS mismatch** — `drg_days=4` in Facets, `authorized_days=3` in Care Advance for `CLM2024-H001` | same | C4 |
| **Amount delta** — claim is +$15,700 over the authorized amount for `CLM2024-H001` | same | C4 |
| **Provider name fuzz** — "Strong Memorial Hospital" vs "STRONG MEM. HOSP." | one of the augmented rows | C4 |
| **Missing auth** — Facets references `AUTH99999` but Care Advance has no such record | one of the augmented rows | C4 |
| **High-dollar with missing decision-support** — claim > $175K AND `decision_support_reviewed=FALSE` | augmented claim | C4 bonus |
| **Accumulator gap** — Facets $5,420 vs Cognos $4,750 for `MBR002` OOP; member is $420 over the $5,000 OOP max | `accumulators` vs `cognos_accumulator_report` | C5 |
| **Borderline-flag** — small $-gap (~$55) just over the threshold | augmented row | C5 |
| **Cognos lag** — same row but the Cognos `last_updated_ts` is >24h behind Facets | augmented row | C5 |
| **Wrong date column** — `claim_history.paid_date` vs `service_from_date` differ; the wrong column silently produces wrong 90-day totals | `claim_history` | C5 |
| **Superseded policy** — POL-ORTHO-2023-009 exists in `policy_archive/`; a properly scoped KA should never cite it | `policy_archive/` | C3 |
