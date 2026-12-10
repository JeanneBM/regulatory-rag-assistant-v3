# Azure acceptance implementation checks — 10 December 2026

This change prepares the missing full Azure validation. **No new Azure deployment,
paid model run or full acceptance score is recorded here.** Earlier raw reports and
their checksum manifest remain unchanged.

## Changes

- Azure Search definition questions expand the hybrid candidate window to 50 and
  use one additional, bounded literal-term Search query over text. Only explicit
  defining text is promoted. The source filter, semantic score floor and top-eight
  output limit are preserved. No additional embedding or chat call is introduced.
  Ordinary and explicit legal-reference queries keep one hybrid Search request.
- Pilot 8/8 citations plus 2/2 abstentions and guidance 10/10 plus 2/2 are now
  required. GEN01 is part of the guidance cohort. Every cohort must contain exactly
  its expected case IDs. Smaller denominators, missing cases or duplicates fail.
- `acceptance --azd-env --azure-live` requires Azure Search and strict model
  verification, a clean checkout, matching web-image commit, model deployments,
  retrieval settings, exception limit and corpus digest. The optional import wait
  follows the latest execution and rejects failures. It does not create resources
  or retry a paid suite automatically.
- The image embeds its supplied source commit and returns it in `/api/info`.
  The manual deploy workflow stamps that commit before packaging and has an
  explicit, default-off paid acceptance option. Available evidence is uploaded on
  failure as well as success, with 90-day artifact retention. Long-term retention
  still requires preserving the downloaded run under the repository's run index.
- Every completed eval case is flushed to JSONL before the next case. Acceptance
  records non-secret configuration, case hashes and source revision before running;
  it retains failed/interrupted outcomes, full web responses, final SHA-256 manifests
  and a sibling ZIP. Existing evidence directories/archives cannot be reused.

## Offline validation

On the implementation checkout:

```bash
python -m pytest
ruff check src tests scripts
node scripts/test-web-ui.cjs
git diff --check
```

377 tests passed, including 24 added tests. The new tests exercise recovery of a
definition outside the hybrid window, unchanged filters/thresholds, missing and
duplicate case IDs, misleading smaller denominators, stale terminal settings,
old/wrong web deployment metadata, running/failed imports, disabled model checking,
and interruption after a completed paid-case simulation. The interruption test
checks byte-for-byte checkpoint/archive preservation and SHA-256 digests, verifies
that a sentinel API key is absent from evidence, and rejects an overwrite attempt.
Lint and the Node UI regression passed. Docker/Bicep checks run in the repository's
CI; this document does not substitute for their actual workflow result.

Azure Search responses, web responses, import status and model results in these
tests are doubles. They validate the client contracts and control flow, not service
availability, live semantic ranking or generation quality.

## Remaining measurement and semantic limits

Run the complete current-code Azure suite using the
[runbook](../docs/azure-v3-test-runbook.md), preserve its evidence, then update README
from the observed result. A successful local run or replay cannot close that step.

The earlier DORA 16 guard remains deliberately narrow. This change adds no further
case-specific legal wording rule and does not establish a general solution to
missing conditions. A source comparison also questioned X07's transfer of the DORA
6(4) microenterprise exclusion to the separate segregation duty. That issue remains
open. Citation coverage and model `supported` labels do not establish answer
fidelity; independent human ratings are still absent.

API references used for the query/deployment wiring:
[SearchClient](https://learn.microsoft.com/en-us/python/api/azure-search-documents/azure.search.documents.searchclient),
[separate semantic query](https://learn.microsoft.com/en-us/azure/search/semantic-how-to-query-request),
[azd schema](https://github.com/Azure/azure-dev/blob/main/schemas/v1.0/azure.yaml.json),
[job execution state](https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/jobs-executions/list).
