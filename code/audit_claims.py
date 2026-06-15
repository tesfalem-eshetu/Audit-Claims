"""Build the Swan case claims audit evidence files.

The script turns the raw CSVs into one claim-level audit table, then exports the
small set of files used by the dashboard and memo. The main idea is: price the
claim, apply known exceptions, and only call something a likely overpayment when
the higher payment is still unexplained.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "outputs"
TOLERANCE = 0.01


def read_csv(name: str) -> pd.DataFrame:
    """Read a source CSV from data/ without guessing column types."""
    # Keep every source field as text at first. Claim IDs, member IDs, and TINs
    # are identifiers, so pandas should not convert them or drop leading zeros.
    return pd.read_csv(DATA_DIR / name, dtype=str, keep_default_na=False)


def clean_text(series: pd.Series) -> pd.Series:
    """Return a stripped string series with blanks instead of null-looking values."""
    return series.fillna("").astype(str).str.strip()


def normalize_tin(series: pd.Series) -> pd.Series:
    """Convert provider TIN values into digit-only join keys."""
    # TINs can appear as "25-4184780" in one file and "254184780" in another.
    # Removing non-digits gives us one stable join key.
    cleaned = clean_text(series).str.replace(r"\D+", "", regex=True)
    return cleaned.mask(cleaned == "")


def parse_date(series: pd.Series) -> pd.Series:
    """Parse source date fields while preserving bad dates as missing values."""
    # The data can contain blank or mixed-format dates. Invalid dates become NaT
    # so they fall into manual review instead of silently passing a check.
    values = clean_text(series).replace("", pd.NA)
    try:
        return pd.to_datetime(values, errors="coerce", format="mixed")
    except (TypeError, ValueError):
        return pd.to_datetime(values, errors="coerce")


def to_number(series: pd.Series) -> pd.Series:
    """Convert money, rate, and unit fields to numeric values for audit math."""
    return pd.to_numeric(clean_text(series).replace("", pd.NA), errors="coerce")


def money(series: pd.Series) -> pd.Series:
    """Round dollar-like amounts to cents for clean evidence files."""
    return series.round(2)


def load_inputs() -> dict[str, pd.DataFrame]:
    """Load every raw table needed by the audit."""
    return {
        "claims": read_csv("claims.csv"),
        "payments": read_csv("payments.csv"),
        "fees": read_csv("fee_schedule.csv"),
        "providers": read_csv("providers.csv"),
        "members": read_csv("members.csv"),
        "eligibility_history": read_csv("members_eligibility_history.csv"),
        "amendments": read_csv("contract_amendments.csv"),
        "carveouts": read_csv("contract_carveouts.csv"),
    }


def prepare_claims(claims: pd.DataFrame) -> pd.DataFrame:
    """Standardize claim fields and create typed columns used by later checks."""
    claims = claims.copy()
    claims["claim_id"] = clean_text(claims["claim_id"])
    claims["member_id"] = clean_text(claims["member_id"])
    claims["provider_tin_raw"] = clean_text(claims["provider_tin"])
    claims["provider_tin_clean"] = normalize_tin(claims["provider_tin"])
    claims["cpt"] = clean_text(claims["cpt"])
    claims["modifier"] = clean_text(claims["modifier"]).str.upper()
    claims["dos_dt"] = parse_date(claims["dos"])
    claims["units_num"] = to_number(claims["units"])
    claims["billed_amt_num"] = to_number(claims["billed_amt"])
    return claims


def prepare_payments(payments: pd.DataFrame) -> pd.DataFrame:
    """Clean payments and collapse them into one payment summary per claim."""
    payments = payments.copy()
    payments["claim_id"] = clean_text(payments["claim_id"])
    payments["paid_amt_num"] = to_number(payments["paid_amt"])
    payments["paid_date_dt"] = parse_date(payments["paid_date"])

    # Payments are grouped to the claim level because one claim can have more
    # than one payment row. The count is kept as evidence for duplicate review.
    grouped = (
        payments.groupby("claim_id", as_index=False)
        .agg(
            total_paid=("paid_amt_num", "sum"),
            payment_count=("paid_amt_num", "size"),
            first_paid_date=("paid_date_dt", "min"),
            last_paid_date=("paid_date_dt", "max"),
        )
    )
    return grouped


def prepare_fees(fees: pd.DataFrame) -> pd.DataFrame:
    """Prepare the fee schedule rates that become the default expected price."""
    fees = fees.copy()
    fees["cpt"] = clean_text(fees["cpt"])
    fees["allowed_unit_amount_num"] = to_number(fees["allowed_unit_amount"])
    return fees[["cpt", "description", "allowed_unit_amount_num"]]


def prepare_providers(providers: pd.DataFrame) -> pd.DataFrame:
    """Prepare provider contract fields keyed by normalized TIN."""
    providers = providers.copy()
    providers["provider_tin_clean"] = normalize_tin(providers["tin"])
    providers["provider_name"] = clean_text(providers["name"])
    providers["provider_specialty"] = clean_text(providers["specialty"])
    providers["provider_contracted"] = clean_text(providers["contracted"]).str.upper()
    providers["contract_start_dt"] = parse_date(providers["contract_start_date"])
    providers["contract_end_dt"] = parse_date(providers["contract_end_date"])
    return providers[
        [
            "provider_tin_clean",
            "provider_name",
            "provider_specialty",
            "provider_contracted",
            "contract_start_dt",
            "contract_end_dt",
        ]
    ].drop_duplicates("provider_tin_clean")


def prepare_members(members: pd.DataFrame) -> pd.DataFrame:
    """Prepare the basic member eligibility window for each member."""
    members = members.copy()
    members["member_id"] = clean_text(members["member_id"])
    members["member_name"] = clean_text(members["name"])
    members["eligible_from_dt"] = parse_date(members["eligible_from"])
    members["eligible_thru_dt"] = parse_date(members["eligible_thru"])
    return members[["member_id", "member_name", "eligible_from_dt", "eligible_thru_dt"]]


def prepare_amendments(amendments: pd.DataFrame) -> pd.DataFrame:
    """Prepare provider contract amendments that can change contract validity."""
    amendments = amendments.copy()
    amendments["provider_tin_clean"] = normalize_tin(amendments["provider_tin"])
    amendments["amendment_type"] = clean_text(amendments["amendment_type"])
    amendments["amendment_effective_dt"] = parse_date(amendments["amendment_effective_date"])
    amendments["new_contract_end_dt"] = parse_date(amendments["new_contract_end_date"])
    amendments["amendment_notes"] = clean_text(amendments["notes"])
    return amendments[
        [
            "provider_tin_clean",
            "amendment_type",
            "amendment_effective_dt",
            "new_contract_end_dt",
            "amendment_notes",
        ]
    ].drop_duplicates("provider_tin_clean")


def prepare_carveouts(carveouts: pd.DataFrame) -> pd.DataFrame:
    """Prepare provider/CPT carve-out rates that can override the fee schedule."""
    carveouts = carveouts.copy()
    carveouts["provider_tin_clean"] = normalize_tin(carveouts["provider_tin"])
    carveouts["cpt"] = clean_text(carveouts["cpt"])
    carveouts["carveout_rate_num"] = to_number(carveouts["carveout_rate"])
    carveouts["carveout_effective_dt"] = parse_date(carveouts["effective_date"])
    carveouts["carveout_notes"] = clean_text(carveouts["notes"])
    return carveouts[
        [
            "provider_tin_clean",
            "cpt",
            "carveout_rate_num",
            "carveout_effective_dt",
            "carveout_notes",
        ]
    ]


def attach_latest_carveout(claims: pd.DataFrame, carveouts: pd.DataFrame) -> pd.DataFrame:
    """Attach the applicable carve-out rate to each claim, when one exists."""
    # Carve-outs are provider/CPT-specific contract exceptions. If more than one
    # matching carve-out exists, use the latest one that was effective by DOS.
    candidate_keys = claims[["claim_id", "provider_tin_clean", "cpt", "dos_dt"]]
    candidates = candidate_keys.merge(
        carveouts,
        on=["provider_tin_clean", "cpt"],
        how="left",
    )
    applies = (
        candidates["carveout_rate_num"].notna()
        & candidates["dos_dt"].notna()
        & candidates["carveout_effective_dt"].notna()
        & (candidates["dos_dt"] >= candidates["carveout_effective_dt"])
    )
    latest = (
        candidates.loc[applies]
        .sort_values(["claim_id", "carveout_effective_dt"])
        .drop_duplicates("claim_id", keep="last")
    )
    latest = latest[
        ["claim_id", "carveout_rate_num", "carveout_effective_dt", "carveout_notes"]
    ]
    return claims.merge(latest, on="claim_id", how="left")


def attach_eligibility_history(
    audited: pd.DataFrame, eligibility_history: pd.DataFrame
) -> pd.DataFrame:
    """Attach member history flags that show whether history covers the DOS."""
    # Eligibility history can explain cases that look invalid from the basic
    # members file alone, such as retroactive reinstatement periods.
    history = eligibility_history.copy()
    history["member_id"] = clean_text(history["member_id"])
    history["period_from_dt"] = parse_date(history["period_from"])
    history["period_thru_dt"] = parse_date(history["period_thru"])
    history["termination_reason"] = clean_text(history["termination_reason"])

    history_member_ids = set(history["member_id"])
    audited["member_has_history"] = audited["member_id"].isin(history_member_ids)

    claim_history = audited[["claim_id", "member_id", "dos_dt"]].merge(
        history, on="member_id", how="left"
    )
    covers_dos = (
        claim_history["period_from_dt"].notna()
        & claim_history["dos_dt"].notna()
        & (claim_history["dos_dt"] >= claim_history["period_from_dt"])
        & (
            claim_history["period_thru_dt"].isna()
            | (claim_history["dos_dt"] <= claim_history["period_thru_dt"])
        )
    )
    claim_history["history_covers_dos"] = covers_dos

    history_summary = (
        claim_history.groupby("claim_id", as_index=False)
        .agg(history_eligible_on_dos=("history_covers_dos", "max"))
    )
    history_summary["history_eligible_on_dos"] = history_summary[
        "history_eligible_on_dos"
    ].fillna(False)

    return audited.merge(history_summary, on="claim_id", how="left")


def add_pricing(audited: pd.DataFrame) -> pd.DataFrame:
    """Calculate expected payment and paid-versus-expected differences."""
    # Keep both the simple fee-schedule price and the final expected price. The
    # simple price shows why something looked suspicious before exceptions.
    audited["simple_expected_paid"] = (
        audited["allowed_unit_amount_num"] * audited["units_num"]
    )

    # Contract carve-outs replace the normal fee schedule unit rate before any
    # modifier is applied.
    audited["carveout_applied"] = audited["carveout_rate_num"].notna()
    audited["unit_rate"] = audited["allowed_unit_amount_num"]
    audited.loc[audited["carveout_applied"], "unit_rate"] = audited.loc[
        audited["carveout_applied"], "carveout_rate_num"
    ]
    audited["unit_rate_source"] = "fee_schedule"
    audited.loc[audited["carveout_applied"], "unit_rate_source"] = "carveout"

    audited["expected_before_modifier"] = audited["unit_rate"] * audited["units_num"]
    audited["modifier_multiplier"] = 1.0

    # Modifier 22 means increased procedural service. Per the project rules, it
    # prices at 120% of the otherwise expected amount.
    audited.loc[audited["modifier"] == "22", "modifier_multiplier"] = 1.2
    audited["modifier_22_applied"] = audited["modifier"] == "22"
    audited["expected_paid"] = (
        audited["expected_before_modifier"] * audited["modifier_multiplier"]
    )
    audited["paid_minus_expected"] = audited["total_paid"] - audited["expected_paid"]
    audited["simple_paid_minus_expected"] = (
        audited["total_paid"] - audited["simple_expected_paid"]
    )
    return audited


def add_contract_flags(audited: pd.DataFrame) -> pd.DataFrame:
    """Evaluate provider contract validity before and after amendments."""
    # Amendments can extend or change a provider contract. We calculate validity
    # before and after the amendment so the output can explain false positives.
    audited["amendment_applied"] = (
        audited["amendment_type"].notna()
        & audited["amendment_effective_dt"].notna()
        & audited["dos_dt"].notna()
        & (audited["dos_dt"] >= audited["amendment_effective_dt"])
    )
    audited["final_contract_end_dt"] = audited["contract_end_dt"]
    amended_end = audited["amendment_applied"] & audited["new_contract_end_dt"].notna()
    audited.loc[amended_end, "final_contract_end_dt"] = audited.loc[
        amended_end, "new_contract_end_dt"
    ]

    audited["provider_missing"] = audited["provider_name"].isna()
    audited["provider_contracted_flag"] = audited["provider_contracted"].eq("Y")
    audited["provider_contract_valid_before_amendment"] = (
        ~audited["provider_missing"]
        & audited["provider_contracted_flag"]
        & audited["contract_start_dt"].notna()
        & audited["dos_dt"].notna()
        & (audited["dos_dt"] >= audited["contract_start_dt"])
        & (
            audited["contract_end_dt"].isna()
            | (audited["dos_dt"] <= audited["contract_end_dt"])
        )
    )
    audited["provider_contract_valid"] = (
        ~audited["provider_missing"]
        & audited["provider_contracted_flag"]
        & audited["contract_start_dt"].notna()
        & audited["dos_dt"].notna()
        & (audited["dos_dt"] >= audited["contract_start_dt"])
        & (
            audited["final_contract_end_dt"].isna()
            | (audited["dos_dt"] <= audited["final_contract_end_dt"])
        )
    )
    audited["amendment_resolved_contract_issue"] = (
        ~audited["provider_contract_valid_before_amendment"]
        & audited["provider_contract_valid"]
        & audited["amendment_applied"]
    )
    return audited


def add_member_flags(audited: pd.DataFrame) -> pd.DataFrame:
    """Evaluate member eligibility using history when history is available."""
    # The members file gives the simple eligibility window. For members with
    # detailed history, the history table becomes the authority for DOS coverage.
    audited["member_missing"] = audited["member_name"].isna()
    audited["member_eligible_simple"] = (
        ~audited["member_missing"]
        & audited["eligible_from_dt"].notna()
        & audited["dos_dt"].notna()
        & (audited["dos_dt"] >= audited["eligible_from_dt"])
        & (
            audited["eligible_thru_dt"].isna()
            | (audited["dos_dt"] <= audited["eligible_thru_dt"])
        )
    )
    audited["history_eligible_on_dos"] = audited["history_eligible_on_dos"].fillna(False)
    audited["member_eligible"] = audited["member_eligible_simple"]
    use_history = audited["member_has_history"].fillna(False)
    audited.loc[use_history, "member_eligible"] = audited.loc[
        use_history, "history_eligible_on_dos"
    ]
    audited["eligibility_history_resolved_issue"] = (
        ~audited["member_eligible_simple"]
        & audited["member_eligible"]
        & audited["member_has_history"].fillna(False)
    )
    return audited


def classify_claims(audited: pd.DataFrame) -> pd.DataFrame:
    """Assign final audit classifications and recoverable amounts."""
    audited["has_payment"] = audited["payment_count"].notna()
    audited["payment_count"] = audited["payment_count"].fillna(0).astype(int)

    # Missing core data blocks a confident conclusion. Those rows are kept in the
    # master file but sent to manual review.
    missing_core_data = (
        audited["dos_dt"].isna()
        | audited["units_num"].isna()
        | audited["allowed_unit_amount_num"].isna()
        | ~audited["has_payment"]
        | audited["expected_paid"].isna()
        | audited["total_paid"].isna()
        | audited["provider_missing"]
        | audited["member_missing"]
    )
    overpaid = audited["paid_minus_expected"] > TOLERANCE
    underpaid = audited["paid_minus_expected"] < -TOLERANCE
    fully_explained = audited["paid_minus_expected"].abs() <= TOLERANCE
    looked_high_before_exceptions = audited["simple_paid_minus_expected"] > TOLERANCE

    # Order matters here. Start with pricing math, then override with more
    # specific review buckets that should not be treated as normal recovery.
    audited["classification"] = "paid_correctly"
    audited.loc[underpaid, "classification"] = "possible_underpayment"
    audited.loc[overpaid, "classification"] = "likely_overpayment"
    audited.loc[
        fully_explained & looked_high_before_exceptions & audited["modifier_22_applied"],
        "classification",
    ] = "do_not_recover_modifier_22"
    audited.loc[
        fully_explained & looked_high_before_exceptions & audited["carveout_applied"],
        "classification",
    ] = "do_not_recover_carveout"
    audited.loc[
        (audited["payment_count"] > 1) & overpaid,
        "classification",
    ] = "duplicate_payment_review"
    audited.loc[
        ~audited["member_eligible"] & ~audited["member_missing"],
        "classification",
    ] = "member_eligibility_review"
    audited.loc[
        ~audited["provider_contract_valid"] & ~audited["provider_missing"],
        "classification",
    ] = "provider_contract_review"
    audited.loc[missing_core_data, "classification"] = "manual_review"

    audited["potential_overpayment"] = audited["paid_minus_expected"].clip(lower=0)
    audited["likely_recoverable_amount"] = 0.0
    likely = audited["classification"] == "likely_overpayment"
    audited.loc[likely, "likely_recoverable_amount"] = audited.loc[
        likely, "potential_overpayment"
    ]

    # This reason column feeds do_not_recover.csv. It also preserves explanation
    # rows that may be paid correctly after an amendment or eligibility history.
    audited["do_not_recover_reason"] = ""
    audited.loc[
        audited["classification"] == "do_not_recover_carveout",
        "do_not_recover_reason",
    ] = "Apparent overpayment is explained by provider/CPT carve-out."
    audited.loc[
        audited["classification"] == "do_not_recover_modifier_22",
        "do_not_recover_reason",
    ] = "Apparent overpayment is explained by modifier 22 pricing."
    audited.loc[
        audited["amendment_resolved_contract_issue"] & (audited["do_not_recover_reason"] == ""),
        "do_not_recover_reason",
    ] = "Apparent provider contract issue is resolved by contract amendment."
    audited.loc[
        audited["eligibility_history_resolved_issue"]
        & (audited["do_not_recover_reason"] == ""),
        "do_not_recover_reason",
    ] = "Apparent member eligibility issue is resolved by eligibility history."

    return audited


def format_outputs(audited: pd.DataFrame) -> pd.DataFrame:
    """Format dates and dollar amounts for CSVs that humans will review."""
    date_cols = [
        "dos_dt",
        "first_paid_date",
        "last_paid_date",
        "carveout_effective_dt",
        "contract_start_dt",
        "contract_end_dt",
        "amendment_effective_dt",
        "new_contract_end_dt",
        "final_contract_end_dt",
        "eligible_from_dt",
        "eligible_thru_dt",
    ]
    for col in date_cols:
        if col in audited:
            audited[col] = audited[col].dt.strftime("%Y-%m-%d").fillna("")

    money_cols = [
        "billed_amt_num",
        "total_paid",
        "allowed_unit_amount_num",
        "carveout_rate_num",
        "unit_rate",
        "simple_expected_paid",
        "expected_before_modifier",
        "expected_paid",
        "paid_minus_expected",
        "simple_paid_minus_expected",
        "potential_overpayment",
        "likely_recoverable_amount",
    ]
    for col in money_cols:
        if col in audited:
            audited[col] = money(audited[col])

    return audited


def export_outputs(audited: pd.DataFrame) -> None:
    """Write the four evidence files used by the memo and dashboard."""
    OUTPUT_DIR.mkdir(exist_ok=True)

    # These columns are the audit trail: source identifiers, pricing inputs,
    # exception flags, final dollars, and the classification used by the memo/UI.
    output_columns = [
        "claim_id",
        "member_id",
        "member_name",
        "provider_tin_raw",
        "provider_tin_clean",
        "provider_name",
        "provider_specialty",
        "cpt",
        "description",
        "modifier",
        "units",
        "units_num",
        "billed_amt",
        "billed_amt_num",
        "dos",
        "dos_dt",
        "total_paid",
        "payment_count",
        "first_paid_date",
        "last_paid_date",
        "allowed_unit_amount_num",
        "carveout_applied",
        "carveout_rate_num",
        "carveout_effective_dt",
        "modifier_multiplier",
        "modifier_22_applied",
        "unit_rate_source",
        "unit_rate",
        "simple_expected_paid",
        "expected_paid",
        "paid_minus_expected",
        "provider_contract_valid",
        "amendment_applied",
        "amendment_resolved_contract_issue",
        "member_eligible",
        "member_has_history",
        "eligibility_history_resolved_issue",
        "potential_overpayment",
        "likely_recoverable_amount",
        "classification",
        "do_not_recover_reason",
    ]
    existing_columns = [col for col in output_columns if col in audited.columns]
    audited_out = format_outputs(audited[existing_columns].copy())

    # The assignment only needs four evidence files. Re-running the script
    # overwrites them so the outputs always match the current logic.
    audited_out.to_csv(OUTPUT_DIR / "all_claims_audited.csv", index=False)
    audited_out.loc[audited_out["classification"] == "likely_overpayment"].sort_values(
        "paid_minus_expected", ascending=False
    ).to_csv(OUTPUT_DIR / "likely_overpayments.csv", index=False)
    audited_out.loc[audited_out["do_not_recover_reason"] != ""].to_csv(
        OUTPUT_DIR / "do_not_recover.csv", index=False
    )

    summary = (
        audited.groupby("classification", as_index=False)
        .agg(
            claim_count=("claim_id", "count"),
            total_paid=("total_paid", "sum"),
            total_expected=("expected_paid", "sum"),
            total_paid_minus_expected=("paid_minus_expected", "sum"),
            likely_recoverable_amount=("likely_recoverable_amount", "sum"),
        )
        .sort_values("classification")
    )
    for col in [
        "total_paid",
        "total_expected",
        "total_paid_minus_expected",
        "likely_recoverable_amount",
    ]:
        summary[col] = money(summary[col])
    summary.to_csv(OUTPUT_DIR / "summary_by_classification.csv", index=False)


def build_audit() -> pd.DataFrame:
    """Run the full audit pipeline and return the claim-level audit table."""
    inputs = load_inputs()

    # Each prepare step standardizes one raw file before the joins. This keeps
    # the merge logic below readable and makes data-quality problems visible.
    claims = prepare_claims(inputs["claims"])
    payments = prepare_payments(inputs["payments"])
    fees = prepare_fees(inputs["fees"])
    providers = prepare_providers(inputs["providers"])
    members = prepare_members(inputs["members"])
    amendments = prepare_amendments(inputs["amendments"])
    carveouts = prepare_carveouts(inputs["carveouts"])

    # Build one claim-level table. Left joins keep every claim in scope, even
    # when supporting data is missing and the row needs manual review.
    audited = claims.merge(payments, on="claim_id", how="left")
    audited = audited.merge(fees, on="cpt", how="left")
    audited = attach_latest_carveout(audited, carveouts)
    audited = audited.merge(providers, on="provider_tin_clean", how="left")
    audited = audited.merge(amendments, on="provider_tin_clean", how="left")
    audited = audited.merge(members, on="member_id", how="left")
    audited = attach_eligibility_history(audited, inputs["eligibility_history"])

    audited = add_pricing(audited)
    audited = add_contract_flags(audited)
    audited = add_member_flags(audited)
    audited = classify_claims(audited)
    return audited


def main() -> None:
    """CLI entry point: build the audit, export files, and print a summary."""
    audited = build_audit()
    export_outputs(audited)

    print(f"Audited claims: {len(audited):,}")
    print(f"Outputs written to: {OUTPUT_DIR}")
    print(audited["classification"].value_counts().sort_index().to_string())


if __name__ == "__main__":
    main()
