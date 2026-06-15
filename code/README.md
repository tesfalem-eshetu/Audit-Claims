# Claims Audit Code

This folder contains a reproducible Python/pandas audit script for the Swan case.

## Setup

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r code/requirements.txt
```

## Run

```bash
python code/audit_claims.py
```

The script reads input files from `data/` and writes four files to `outputs/`:

- `all_claims_audited.csv`
- `likely_overpayments.csv`
- `do_not_recover.csv`
- `summary_by_classification.csv`

## What The Script Does

For every claim, the script:

1. Cleans provider TINs, dates, modifiers, and numeric fields.
2. Aggregates payments by claim.
3. Applies fee schedule, carve-out, and modifier pricing rules.
4. Checks provider contract status after amendments.
5. Checks member eligibility after eligibility history.
6. Classifies each claim into a memo-ready audit category.

