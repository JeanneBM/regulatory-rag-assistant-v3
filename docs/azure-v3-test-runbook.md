# v3 on Azure: acceptance runbook

**Status: full Azure v3 technical/citation acceptance passed on 11 December 2026**
at application commit `3fb3f66`: 38 cases plus web smoke, zero technical errors.
Linking-on retrieved 8/8 expected exceptions, cited 4/8 and cited or displayed 8/8.
This is not independent semantic fidelity validation; source-comparison concerns
and human review remain open. See [results](../evidence/v3-azure-acceptance-result-2026-12-11.md)
and [derived metrics and original-file checksums](../evidence/model-runs/2026-12-11/azure-acceptance-summary.json).
Earlier local failed runs remain unchanged. The instructions below are for a new
deployment; do not rerun paid cases just to inspect retained outputs.

**Release `v3.0.0`** (application code `602a3d0`) has not been run on Azure. Its
[validation](../evidence/release-validation-2026-12-15.md) used local TF-IDF retrieval.
To accept the release on Azure, check out tag `v3.0.0` and follow this runbook.
`REGRAG_CLAIM_REPAIR` (default `true`) and `REGRAG_EXCEPTION_AUDIT` (default `false`)
are azd settings exported to both the app and the CLI; keep the defaults for a run
comparable with the local validation.

## What is ready

Azure Search now handles definition intent as well as local TF-IDF: a bounded
literal-term search can recover a defining page outside the hybrid top eight.
Only explicit defining text is promoted; source filters and semantic score floors
still apply. This is general query logic, not a GEN01-to-page mapping. It adds one
Search request for definition intent and no additional embedding or chat call.
The retained Azure run includes GEN01 and passed its expected-source citation check.
This observed development result does not guarantee all future definition queries.

The full test runs these cohorts separately:

| Cohort | Cases | Required result |
| --- | --- | --- |
| Exceptions, linking on | 8 | Expected sources cited 8/8; all eight expected exceptions retrieved and cited or shown with source text |
| Exceptions, linking off | 8 | Complete cohort, no technical errors; coverage is an informational ablation within v3 |
| Pilot | 10 | Expected sources cited 8/8, correct abstentions 2/2 |
| Guidance | 12 | Expected sources cited 10/10, correct abstentions 2/2, including GEN01 |
| Deployed web smoke | 1 | Answer with claims, `exception_check` and the AI Act 53(2) source text in evidence |

Every cohort must contain exactly the expected case IDs, without missing or
repeated cases. Pilot and guidance thresholds now block acceptance; a missing
GEN01 citation can no longer be hidden behind an informational result. These are
citation and abstention criteria, not a semantic fidelity score.

## Full Azure path

Requirements: Python 3.11+, Azure CLI, Azure Developer CLI **1.24.3 or newer**
(`azd version`; older versions silently drop build arguments for remote builds, so
the image would not carry the commit and preflight would stop), an authenticated
account with deployment/RBAC rights and access to the data plane. Use a **dedicated lab azd
environment and resource group**. The template creates its own OpenAI, Search,
Storage, Registry and Container Apps resources; it does not reuse the shared
`rg-ai-rag-joanna` or `rg-foundry-story-coder` resources.

From the existing repository, update the code and install the CLI:

```bash
git switch main
git pull --ff-only
python -m pip install -e ".[local]"
az login
azd auth login
```

If a virtual environment is needed, activate the existing one first. In Windows
Git Bash use `source .venv/Scripts/activate`; on Linux use
`source .venv/bin/activate`.

Check the model and version available in the selected region before provisioning:

```bash
az cognitiveservices model list --location polandcentral -o table
azd env new regrag-v3-lab
azd env set AZURE_LOCATION polandcentral
# Set AZURE_OPENAI_CHAT_MODEL, AZURE_OPENAI_CHAT_MODEL_VERSION and
# AZURE_OPENAI_CHAT_SKU to the chosen available configuration if needed.
azd env set REGRAG_APPLICATION_COMMIT "$(git rev-parse HEAD)"
azd up
```

PowerShell uses this commit-setting command instead:

```powershell
azd env set REGRAG_APPLICATION_COMMIT (git rev-parse HEAD)
```

`azd up` incurs resource charges. Search Basic has a standing charge while it
exists. An Azure budget is an alert, not a spending cap. Configure optional ingress
IP restrictions and budget email before provisioning if needed. The web endpoint
must be reachable from the machine running the test.

For an already provisioned dedicated lab, select it, set the current commit again,
and run `azd deploy` instead. The postdeploy hook updates the ingest image and
starts an import. **Redeploy after every application commit being evaluated.**
The Docker image embeds the supplied commit; `/api/info` returns it.

Run the complete acceptance test:

```bash
python -m regrag acceptance --azd-env --azure-live --wait-ingest 1800
```

This works in Git Bash and PowerShell. It creates a unique output directory and
prints the ZIP path. Do not prepopulate that directory with a commit companion;
the command writes its own provenance. Use `--output <new-empty-directory>` only
when a specific path is needed. Existing evidence and ZIPs are never overwritten.

`--azure-live` requires `--azd-env` and the web smoke. It prefers azd's application
settings over old terminal exports such as `REGRAG_BACKEND=local`. Application
settings that azd does not provide (for example `AZURE_OPENAI_API_KEY` or
`REGRAG_TOP_K` left over from a local run) are removed from the test process and
their names printed; the lab accepts Entra ID only, so a leftover key would fail
every model call. `REGRAG_LOCAL_DIR` is kept. Before the paid suite, it checks:

1. Azure Search, strict model verification and a clean source checkout.
2. The latest import execution succeeds; an older successful execution cannot
   substitute for a newer running or failed one.
3. The web image identifies the same commit, model deployments, retrieval settings
   and exception limit as the CLI.
4. Web and CLI corpus digests match and the expected v3 exception links exist.

Failures stop before generation or verification calls. The final retrieval probe
uses a query embedding on Azure; preflight is not entirely free of model tokens.
CLI retrieval errors stop the run and retain its evidence. Role propagation and
Container Apps startup may need time after provisioning; inspect a failed
preflight before starting another paid suite.

Expect roughly 200–250 thousand tokens for planning, not as a guaranteed upper
bound. The first local 38-case run recorded 163,606 tokens but did not count all
failed-call usage. Repairs, completion calls, models and answer lengths change the
cost. Previous local results remain useful for debugging, but cannot establish
Azure Search or deployed-web behaviour.

## Evidence and interrupted runs

The output contains:

- `application-commit.txt`, `run-metadata.json`: commit, dirty state, non-secret
  settings, case-file SHA-256 digests, corpus digest and final execution state;
- `deployed-info.json`, and `ingest-execution.json` when waiting was requested;
- each cohort's JSON/Markdown report and `cases-*.jsonl`, flushed to disk after
  every completed question, before the next paid case;
- `suite-progress.json`, the completed cohorts so far;
- `web-response.json`, including the web answer, quotations and reported usage;
- `acceptance-summary.json` and `.md`, including failed preflight or interrupted
  execution; `checksums.json` and a sibling ZIP of the exact evidence bytes.

A normal interruption (Ctrl+C) seals the available evidence. A hard process kill
may prevent the ZIP and summary from being finalized; the already flushed JSONL
and completed reports remain. Read these before spending tokens to repeat cases.
There is no automatic resume or pooling across code/model versions. A checkpoint
or focused follow-up must never be reported as a completed 38-case acceptance run.
Reported usage may omit a model request that failed before returning usage.

After the run, all required rows must pass. Preserve the full directory/ZIP,
including failures, as a new entry under `evidence/model-runs/`, with checksums and
provenance. Update README only from the actual result. Earlier raw reports remain
unchanged. A passed full run is still not an independent review of answer fidelity.

## GitHub Actions alternative

The manual **Deploy to Azure** workflow has an opt-in `run_acceptance` checkbox
(default false). With it selected, the job provisions/deploys, embeds the checked
out commit, waits for ingest, runs the same full Azure command and uploads available
evidence even after failure. The Actions artifact is retained for 90 days; download
and preserve it in the repository's retained-run index for durable evidence.
The workflow does not delete infrastructure after the test.

Configure the `azure` GitHub environment's OIDC registration and repository
variables `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`,
`AZURE_ENV_NAME`, `AZURE_LOCATION`. Its principal needs deployment/RBAC rights.
Optional variables include model name/version/SKU, `AZURE_SEARCH_SKU`,
`REGRAG_ALLOWED_IP_RANGES`, `AZURE_BUDGET_AMOUNT`, `AZURE_BUDGET_EMAIL`.
An IP allowlist must admit the Actions runner if this route is used.

## Cleanup

After preserving the evidence, inspect the selected environment and resource group:

```bash
azd env select regrag-v3-lab
azd env get-value AZURE_RESOURCE_GROUP
```

Only when this is the dedicated lab group created for this test:

```bash
azd down --purge
```

Keep the shared model resources in `rg-ai-rag-joanna` and
`rg-foundry-story-coder`. Do not use blanket cleanup against them.

## Local comparison and known limitations

`regrag acceptance --no-web` remains available with a configured existing Azure
OpenAI deployment and local retrieval. It records a local run, not full Azure
validation. Review the already saved outputs before rerunning unchanged cases.

The captured DORA 16 scope-condition omission has a narrow offline guard. It does
not cover arbitrary missing conditions. A separate source comparison of X07 also
found a possible transfer of the DORA 6(4) microenterprise exclusion from the first
sentence to the segregation duty in the second sentence. That issue remains a
semantic limitation, not a claimed fix. No additional case-specific rule has been
added here. Human fidelity ratings remain open; the reports include the review
column, and a model `supported` label does not establish semantic completeness.
