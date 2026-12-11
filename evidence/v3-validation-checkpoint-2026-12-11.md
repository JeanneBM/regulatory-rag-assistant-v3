# v3 validation checkpoint — 11 December 2026

Status: offline validation passed; full Azure acceptance and independent human review remain open.

## Revision and execution

Checked application commit: `4f077ed6a041df0672e98c8cb566e540fc48416a`.
A fresh isolated Python 3.12 environment was installed with `pip install -e ".[dev]"`.

- Full pytest run: **388 passed in 3.48 seconds**.
- Ruff on src, tests and scripts: passed.
- Node web regression: passed (official citation links, hostile URL rejection, exception notice and stale-evidence cleanup).
- Previous audit checked all 18 original retained files against their SHA-256 manifest: no mismatch.
- No Azure deployment, generation, embedding or verification call was made in this checkpoint.

These checks include test doubles and replay of previously seen outputs. They are implementation/regression checks, not a fresh model-quality score. Bicep, container and corpus retrieval checks passed in [CI for the same commit](https://github.com/JeanneBM/regulatory-rag-assistant-v3/actions/runs/48792333009); they were not repeated locally.

## Targeted AI source comparison

Input: [original X07/GEN01 report](model-runs/2026-12-10/completeness-134452/eval-20261210T134515Z.json), application commit `50f61f37f080b9852670251b75462fc0f41f6a66`.
Claims below are numbered by their order within each case's `claims` array.
Assessment compares statements with their attached quotations; it does not determine legal applicability or verify the source's current legal status.

This is an AI assessment of nine development claims, not independent human/expert review, a held-out evaluation or a measurement of current generated answers. Original outputs and model labels are unchanged.

| Case / claim | AI assessment | Source-comparison rationale |
| --- | --- | --- |
| X07 / 1 | No discrepancy found against own quotation | The framework obligation and its purpose follow Article 6(1). Cross-provision exceptions still need answer-level treatment. |
| X07 / 2 | No discrepancy found against own quotation | Retains the mitigation measures and the competent-authority request condition in Article 6(3). |
| X07 / 3 | No discrepancy found against own quotation | Retains the microenterprise exclusion, audit-plan basis, auditor expertise and independence, and risk-proportionate frequency/focus in Article 6(6). |
| X07 / 4 | Partial: apparent qualifier transfer | The quote's Article 6(4) first sentence excludes microenterprises for assigning responsibility to a control function. Its second sentence restarts with financial entities and requires segregation/independence. The generated single sentence carries the first exclusion across both obligations. This apparent narrowing needs human confirmation and is not caught by the recorded Article 16 guard. |
| X07 / 5 | Partial: missing condition | For institutions exempted under Directive 2013/36/EU, the quotation includes a Member State decision concerning the Article 2(4) option. The statement omits that condition. Current code flags this captured claim as partial; the historical model label stays supported. |
| GEN01 / 1 | No discrepancy found against own quotation | Preserves the definition, confident false content, divergence/contradiction and alternative terminology. |
| GEN01 / 2 | No discrepancy found against own quotation | Design/training-distribution explanation and the contextual risks follow the page. |
| GEN01 / 3 | No discrepancy found against own quotation | Preserves conditional risk wording, the healthcare example and consequential-decision context. |
| GEN01 / 4 | No discrepancy found against own quotation | Confabulated explanations/citations and false human-trait assertions occur on the cited page. |

Seven statements have no discrepancy identified in this limited comparison; two have scope concerns. This must not be reported as a general 7/9 accuracy estimate. No new runtime rule was added and no semantic issue is claimed resolved here.

## Azure continuation

This execution environment has neither Azure CLI nor azd nor a selected authenticated Azure lab. The user agreed to continue Azure work in their terminal.

Start with read-only checks from the user's repository checkout:

```bash
git status --short
git rev-parse HEAD
az version --query '"azure-cli"' -o tsv
azd version
az account show --query '{subscription:name,state:state}' -o json
azd env list
```

Do not publish full environment exports, keys or tokens. Inspect the selected lab's resource inventory and pricing before provisioning or paid acceptance. No spending ceiling has been agreed in this checkpoint.

After environment readiness, follow the [full Azure runbook](../docs/azure-v3-test-runbook.md). Deploy the exact application revision, wait for import, and run all four cohorts (38 cases) plus web smoke. Preserve checkpoints, checksums and the archive even on failure. A passing technical/citation result still leaves independent human review open.
