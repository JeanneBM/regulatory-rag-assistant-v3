# v3 on Azure: test runbook

The first model-backed run used an existing GPT-4.1 deployment and local retrieval on
10 December. It failed acceptance; see the [analysis](../evidence/v3-model-run-2026-12-10.md).
The full Azure AI Search deployment has not been tested for v3. One command,
`regrag acceptance`, runs the whole v3 test set and writes evidence into one folder.

## Recorded focused check: X07 and GEN01

This check ran at commit `50f61f3`, with 2/2 expected citations and no technical
errors. The [result analysis](../evidence/v3-completeness-result-2026-12-10.md)
records the remaining X07 scope-condition omission. Review those retained outputs
before paying to repeat either case. The commands below document the procedure for
a new run when changed code or settings justify one; they are not a request to rerun
the unchanged experiment.

The subsequent known-condition guard can be checked on the retained X07 output
without paying for another call:

```bash
python -m pytest tests/test_recorded_scope_condition.py tests/test_saved_outputs.py
```

It marks the recorded omission `partial` under the current rules. It does not mean
that the historical model wrote a corrected answer. New generation quality still
needs its own explicitly labelled measurement and human source review.

The two saved four-case follow-ups below already ran, with no technical errors.
Their original reports are [retained](../evidence/model-runs/README.md). After the
exception-budget and definition-priority change, run only the changed X07/GEN01
cases first, using the same model settings. This Bash example creates a unique
directory so another run cannot overwrite the previous run's commit companion:

```bash
regrag_run_stamp="$(date -u +%Y%m%dT%H%M%SZ)"
regrag_run_output=".local/v3-completeness-${regrag_run_stamp}"
mkdir -p "$regrag_run_output" &&
git rev-parse HEAD > "$regrag_run_output/application-commit.txt" &&
python -m regrag eval --cases eval/completeness-retest-2026-12-10.json --output "$regrag_run_output"
```

Check GEN01's definition source and answer relevance. For X07, read whether the
answer now states the scope exception; merely displaying it in the warning is a
separate outcome. Its conservative full-fragment citation metric can still be
incomplete even when one claim explains the shared scope correctly. Retain the
whole output directory. `generation_stats` records the new completion and repair
counts. Do not combine old cases and this follow-up into a new full-run score.

## Earlier focused follow-up to the first run

After updating to the length-repair and exception-wording fix, keep the same model
and settings and run only X01, X03, X07 and D03 first:

```bash
python -m regrag eval --cases eval/live-retest-2026-12-10.json --output .local/v3-retest-2026-12-10
```

This is a four-case regression retest, not a replacement 38-case acceptance score or
an unseen evaluation. Keep the original run unchanged. Verify that X01/X07 no longer
fail on length, and inspect X03/D03 after semantic verification. A change to keyword
recognition only allows claims to reach the model verifier; it does not mark them
supported automatically. If this passes, schedule the full acceptance comparison.

## What the run does

| Step | What it checks | Tokens |
| --- | --- | --- |
| Preflight | The corpus behind the retriever has v3 links: AI Act 53(2) is linked to 53(1)(a) and (b); GPAI Transparency is linked to 53(2); the 53(1) question brings 53(2) into the evidence. Stops before any model call if not. | none |
| `exceptions-linking-on` | `eval/exceptions.json`, 8 questions whose answer needs an exception in another provision, with v3 linking | yes |
| `exceptions-linking-off` | The same 8 questions with linking off (v2 behaviour): the before/after comparison | yes |
| `pilot` | `eval/pilot.json`, 10 questions: citations and abstentions compared with v2 | yes |
| `guidance` | `eval/ai-guidance.json`, 12 questions on NIST and the GPAI Code | yes |
| Web smoke (optional) | One question through the deployed web API; the answer must carry `exception_check` | yes |

Output: one folder with a JSON and a Markdown report per run (every claim, its quotation,
verifier label and an empty manual-review column) plus `acceptance-summary.md` and
`acceptance-summary.json`. Exit code 1 when a required criterion fails.

**Expected token use:** about 200–250 thousand tokens in total, estimated from v2's
112,611 tokens for 22 cases; v3 runs 38 cases plus one web question, with one
verification call per answered question.

## Required criteria

| Criterion | Required |
| --- | --- |
| Preflight checks pass | yes |
| No technical errors in any run | yes |
| Linking on: every expected exception reaches the model (8/8) | yes |
| Linking on: every expected exception is cited in the answer or shown to the reader by the completeness check | yes |
| Linking on: every answerable exception case has an answer citing its expected source | yes |
| Web API answers and returns `exception_check` (if the web smoke runs) | yes |
| Linking off: same questions, for comparison | information |
| Pilot and guidance: citations and abstentions no worse than v2 (8/8 and 2/2; 10/10 and 2/2) | information |

"Cited in the answer" is reported separately and requires citations to all matching
exception units, not just one point of a provision. All expected exceptions stay in
the denominator, including cases with abstentions or errors. Cited-or-shown coverage
can combine citations with the full missing source text displayed to the reader;
an unavailable quotation does not count as displayed. Acceptance rejects a partial
denominator such as 1/1 when eight exceptions were expected.

`exception_check.complete` describes citation coverage only. Review whether the
claims actually state the exceptions and preserve their conditions before quoting
results. The warning panel follows counter-exceptions even when their parent was
not cited; for AI Act 6(3), verify that the profiling qualification is visible.

## Path A: full Azure stack (as in v2)

Requirements: [Azure Developer CLI](https://aka.ms/azd), Azure CLI, Python 3.11+, and
Owner (or Contributor plus Role Based Access Control Administrator) on the subscription.
Check the model first: the default `gpt-4.1-mini` version `2025-04-14` is deprecated
(retirement listed for 14 April 2027). If it cannot be deployed in your subscription,
set `AZURE_OPENAI_CHAT_MODEL` and `AZURE_OPENAI_CHAT_MODEL_VERSION` to an available model.

```bash
git clone https://github.com/JeanneBM/regulatory-rag-assistant-v3 && cd regulatory-rag-assistant-v3
python -m venv .venv && source .venv/bin/activate      # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[local]"

az cognitiveservices model list --location polandcentral -o table   # model availability

azd auth login && az login
azd env new regrag-v3
azd env set AZURE_LOCATION polandcentral
azd env set REGRAG_ALLOWED_IP_RANGES "<your public IP>/32"   # optional; then the web smoke works only from that IP
azd env set AZURE_BUDGET_AMOUNT 50 && azd env set AZURE_BUDGET_EMAIL you@example.com   # optional
azd up
```

`azd up` provisions the resources, deploys the v3 image and starts the first import. The
import builds a **new schema v3 index** with the exception links. Wait until it has
succeeded (allow 10–15 minutes; it can take longer):

```bash
az containerapp job execution list -n "$(azd env get-value INGEST_JOB_NAME)" -g "$(azd env get-value AZURE_RESOURCE_GROUP)" -o table
```

PowerShell:

```powershell
az containerapp job execution list -n (azd env get-value INGEST_JOB_NAME) -g (azd env get-value AZURE_RESOURCE_GROUP) -o table
```

Then run the acceptance command. `--azd-env` reads the endpoints, deployment names and
`WEB_URL` from azd, so the same line works in Git Bash and PowerShell:

```bash
regrag acceptance --azd-env
```

Add `--no-web` if the web app is restricted to another IP. The output folder is printed
at the end (default `.local/acceptance-<UTC time>/`).

## Path B: cheaper, without Azure AI Search

Uses the local corpus and TF-IDF retrieval with an existing Azure OpenAI chat deployment
(for example the one from v1 or v2). No Container Apps, Search or Storage are created.

```bash
export AZURE_OPENAI_ENDPOINT=https://<your-resource>.openai.azure.com/
export AZURE_OPENAI_CHAT_DEPLOYMENT=<your chat deployment>
az login     # needs the Cognitive Services OpenAI User role; or export AZURE_OPENAI_API_KEY=<key>
regrag acceptance --no-web
```

PowerShell:

```powershell
$env:AZURE_OPENAI_ENDPOINT = "https://<your-resource>.openai.azure.com/"
$env:AZURE_OPENAI_CHAT_DEPLOYMENT = "<your chat deployment>"
az login
regrag acceptance --no-web
```

The first run downloads the sources into `.local/` (no manual download). Path B tests the
answer design; it does not test Azure AI Search or the deployment.

## After the run

1. Open `acceptance-summary.md`. Required criteria must all say `pass`.
2. In `exceptions-linking-on/eval-*.md`, fill in the manual-review column for every shown and
   rejected claim: is the statement fully supported by its quotation, including conditions?
   Check in particular whether the exception claims keep their limits (for example
   "unless the models present systemic risks").
3. Keep the whole output folder. Copy it to `evidence/azure-v3-<date>/` and commit it, or
   send it over and the evidence summary and README status can be written from it.
4. **Remove everything:** `azd down --purge` (Path A). Path B creates nothing to remove.

Preserve earlier artifacts byte for byte. The repository's retained-run index and
checksum manifest distinguish original model results from derived offline replay.
Use the saved outputs for debugging before paying for another call; make a new
run directory when code, corpus or model configuration changes.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Preflight: "the index behind the alias probably predates schema v3" | The import has not finished, or failed. Check the job executions; rerun the job (`az containerapp job start ...`). |
| Preflight: links missing, lookups work | The corpus was imported by an older image. Redeploy (`azd deploy`) and rerun the import job. |
| 403 from Search or OpenAI right after `azd up` | Role assignments can take a few minutes to apply. Wait and retry. |
| 429 / rate limit | The suite runs one question at a time; rerun later or raise the deployment capacity. |
| Web smoke fails with 403 | `REGRAG_ALLOWED_IP_RANGES` does not include your IP. Use `--no-web` or add the IP. |
| Model deployment cannot be created | Choose an available model and set `AZURE_OPENAI_CHAT_MODEL` / `_VERSION` before `azd up`. A different model needs its own evaluation. |

## GitHub deploy workflow (optional)

To deploy from GitHub Actions instead of a workstation, create an app registration with a
federated credential for `repo:JeanneBM/regulatory-rag-assistant-v3:environment:azure`, grant
it Owner (or Contributor plus Role Based Access Control Administrator), and set the
repository variables `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`,
`AZURE_ENV_NAME` and `AZURE_LOCATION`. The acceptance run still happens from a workstation.

