# Memo: 2025 Claims Payment Leakage Review

**To:** CFO  
**From:** Claims Audit Review  
**Subject:** Likely payment leakage and recovery recommendations

## Executive Summary

I reviewed 50,000 claims against payments, fee schedule rates, provider contracts, member eligibility, contract amendments, carve-outs, and modifier pricing notes. The strongest recoverable findings are:

- **Likely fee-schedule overpayments:** 68 claims, **$19,905.24**
- **Duplicate-payment review:** 8 claims, **$1,837.00**

Total recommended recovery review is **$21,742.24**. Confidence is high that these are real discrepancies in the provided data because the calculation applies fee schedule rates, units, carve-outs, modifier 22, provider contract amendments, and eligibility history before classifying claims.

## Findings

### 1. Claims Paid Above Expected Contracted Amount

I found 68 claims where total paid exceeded the expected allowed amount after applying known pricing exceptions. The issue appears concentrated: Pacific Heights Heart Center accounts for 28 claims and **$10,423.83**, and Castro Bone & Joint accounts for 22 claims and **$5,353.18**.

Example: `CL00147778` was submitted by Pacific Heights Heart Center with TIN `25-4184780`, normalized to `254184780`. CPT `59400` has a fee schedule rate of `$3,200`; with 2 units, expected payment is `$6,400.00`. The claim paid `$12,182.91`, for a difference of **$5,782.91**. No modifier, carve-out, amendment, or eligibility exception explains the higher payment.

Other examples include `CL00122779` (**$2,289.15**) and `CL00142683` (**$1,800.32**). In 50 of the 68 likely overpayment claims, paid amount matched billed amount, suggesting some claims may have bypassed fee-schedule pricing and paid at or near billed charges.

### 2. Potential Duplicate Payments

I found 8 claims with multiple payment rows where total paid exceeded expected amount by **$1,837.00**.

Example: `CL00137119` paid twice. Expected payment was `$850.00`; total paid was `$1,700.00`, creating an apparent duplicate overpayment of **$850.00**. The member was eligible, provider contract was valid, and no modifier or carve-out explains the excess.

## Items I Recommend NOT Recovering

Some claims looked suspicious under the base fee schedule but were correct after reference-file checks:

- `CL00106252`: CPT `72148` normally prices at `$480`, but Nob Hill Pediatric Group has a valid carve-out rate of `$720`; paid amount was `$720`. Do not recover.
- `CL00143602`: CPT `72148` with modifier `22` correctly pays at `1.20x`; `$480 * 1.20 = $576`, and paid amount was `$576`. Do not recover.
- `CL00136717`: Provider contract looked expired in `providers.csv`, but the contract amendment extended Glen Park Dermatology Group; paid amount matched expected. Do not recover.
- `CL00146171`: Member eligibility looked questionable in the primary member file, but eligibility history showed coverage on the date of service. Do not recover.

In total, the script identified **21 do-not-recover rows**: 5 carve-out claims, 6 modifier-22 claims, 4 contract-amendment resolutions, and 6 eligibility-history resolutions.

## Other Review Items

There are 15 member-eligibility review claims totaling `$1,345.00` paid. There are also 1,564 provider-contract review claims, but only 43 of them carry any payment dollars; those 43 total `$23,392.00`, while the remaining 1,521 were paid `$0.00`. These are not pricing overpayments: paid amount equals expected on the paid examples I reviewed. I would treat them as operational review items, not recovery requests, until eligibility and contract records are validated.

## Recommendations

Operationally, pursue recovery review for the **$21,742.24** in likely fee-schedule overpayments and duplicate payments, starting with the highest-dollar claims. Before sending recovery letters, validate provider agreements and payment histories, and escalate recovery language to legal/compliance.

Technically, add automated controls that normalize provider TINs before pricing, require fee-schedule/carve-out/modifier pricing before payment release, block or review duplicate payment rows, and require an exception reason whenever paid amount exceeds expected amount. Keep eligibility history and contract amendments in the pricing/audit path so valid exceptions are not mistakenly recovered.
