# Pricing Reference Notes

This document covers a few non-obvious pricing rules that apply to certain
claim configurations. The fee schedule (`fee_schedule.csv`) gives the base
allowed amount per CPT.

## Modifier-driven adjustments

| Modifier | Meaning | Payment effect |
| --- | --- | --- |
| `25` | Significant, separately identifiable E&M | None on the modified line; billing convention only |
| `59` | Distinct procedural service | None on payment; bypasses NCCI bundling for documentation |
| `RT` / `LT` | Right / left side | None |
| `22` | Increased procedural services | **Pays at 1.20x of the fee schedule allowed amount** when documented for unusual complexity. Applies to imaging and select procedural codes. |

## Carve-out rates

A small number of providers have negotiated rate carve-outs for specific
high-volume CPTs. Carve-out rates are recorded in `contract_carveouts.csv`
when applicable.

## Contract amendments

Contracts can be amended mid-term to extend, terminate, or change rates.
When an amendment exists, it overrides the dates in `providers.csv`. See
`contract_amendments.csv`.
