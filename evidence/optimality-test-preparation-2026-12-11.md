# Optimality comparison: offline preparation, 11 December 2026

Status: **prepared; no new model evaluation or Azure deployment performed**.
Implementation base: `0ff3896b95ea339a249d0577918b3d87c832c371`.

The [protocol](../docs/optimality-comparison.md) and
[runner](../src/regrag/optimality.py) compare current v3 without linking, with
linking, and with linking plus the optional audit. The 24-question AI-authored
draft covers all seven corpus sources, 20 source families, 12 exception/scope
cases, six ordinary answerable questions and six refusal controls. Its question
strings do not duplicate the top-level historical evaluation case files.
Reference text and source hashes are included; expert reference review is pending.

Completed offline checks:

- `ruff check src tests scripts`: passed.
- `python -m pytest`: **457 passed**, including 15 new experiment-integrity checks.
- `node scripts/test-web-ui.cjs`: passed.
- `git diff --check`: passed.
- Offline preparation: 24 questions x 3 repeats x 3 arms = **216 scheduled answers**;
  no assistant or model client was built by preparation.
- A deliberate negative execution check with that pending-review plan was refused
  before client creation. No runtime, SDK-usage or result files were created.

Prepared all-source plan SHA-256:
`8d0bf26ff6f01fc86d0ec5669f7aa5f4abda1e7ec206161d023839672d472792`.
This is the preparation preview, not a human-approved collection plan. Approval or
any reference/threshold changes require a newly prepared plan with a new hash.

The integrity tests exercise hashed source references, duplicate questions, each
arm/repeat appearing exactly once, immutable preparation, pending-review and
execution gates, SDK usage accounting before parser failure, unknown usage on
failed requests, masking of arm/model verdicts, incomplete/changed evidence,
missing/contradictory reviews, unnecessary withholding, and source-family bootstrap
grouping. A simulated auditor that blocks every correct draft cannot win.
Those simulations are synthetic functional checks, not measured model outcomes.

No new answer-quality percentage, audit detection rate, latency comparison, PLN
cost or optimality result is claimed. Historical model evidence is unchanged.
