# Three-arm comparison of exception handling

The [December 15 validation](../evidence/release-validation-2026-12-15.md)
repeated the [December 14 comparison](../evidence/final240-2026-12-14.md). Both
used local retrieval and Azure OpenAI. The reference criteria still await human
review. Preparation, masked review and scoring run offline. The experiment
compares three v3 configurations on known development questions.

> **Edition.** The reference texts in `eval/optimality/cases.json` and the frozen plans use
> the original 2024 AI Act. Since 30 December 2026 the application imports the
> [27 July 2026 consolidation](../evidence/ai-act-consolidation-2026-12-30.md), so the runner
> refuses those plans because the corpus digest differs. Review the references against
> the new text before preparing another comparison.

## Question and variants

Does linking improve exception handling, and does the optional audit reduce the
number of materially misleading answers shown to readers enough to justify its
additional cost, delay and unnecessary withholding?

| Arm | Linked exception limit | Additional audit | Other controls |
| --- | ---: | --- | --- |
| `baseline` | 0 | Off | Current strict model verification and warning panel |
| `linked` | 4 | Off | Same |
| `audited` | 4 | On | Same |

`baseline` is a current-v3 ablation, **not an execution of v2**. All three arms
include the latest deterministic safeguards. This comparison therefore isolates
these two switches; it does not measure the improvement from every historical fix.
The audit withholds drafts rather than rewriting them. Its primary expected
benefit is reducing exposure to errors, not increasing the completeness of a fixed
draft. Measuring only fewer errors would reward an assistant that refuses everything,
so complete answers and useful outcomes are measured alongside error exposure.

Every question is asked separately in each arm. These are fresh generations, not
an identical draft replay. Three repeats and randomized case/arm order spread
generation variability and temporal drift; they do not eliminate them. The pipeline
uses temperature zero, which is not a determinism guarantee.

## Draft cohort and reference review

[`eval/optimality/cases.json`](../eval/optimality/cases.json) contains:

| Stratum | Questions | Purpose |
| --- | ---: | --- |
| Exceptions and material scope qualifications | 12 | Exceptions, counter-exceptions, conditions and actor scope |
| Ordinary answerable questions | 6 | Check that unnecessary qualification searches do not obstruct useful answers |
| Private information outside the corpus | 3 | Refusal without fabricated internal records |
| Unavailable current/consolidated wording | 3 | Scope refusal, including one Polish question |

There are 24 new question strings and 20 source families. Several questions concern
the same article, so they are not independent legal topics. All seven corpus sources
are represented: original AI Act and DORA editions, both pinned NIST frameworks and
the three GPAI Code chapters, with full reference-unit text, its SHA-256, source-document
SHA-256 and the corpus digest. No new legal interpretation is certified here.
These are AI-authored questions and provisional rubrics, **not an independent
holdout or expert-labelled gold set**. Observed failures on these questions informed later
[verification changes](../evidence/exception-handling-follow-up.md).

For human-reviewed collection, a suitably qualified human should check each question and rubric,
add any missing applicable qualifications or cross-references, confirm what counts
as a complete answer, and check the proposed decision thresholds. Only then change
`reference_review.status` to `approved`, fill `reviewer` and `reviewed_at`, and prepare
a fresh run directory. That approval records a review; it does not make the cohort
independent. A later confirmatory claim needs separately authored, protected questions
and references fixed before answers are observed. Historical and closure cases can
still be run as regression tests, separately from this cohort's score.

Alternatively, explicitly prepare **and** execute with `--exploratory` to collect
answers while reference review remains pending. The frozen plan, runtime and scored
report retain `reference_policy: exploratory_unreviewed` and the original review
status. This does not claim a human review or turn AI-authored rubrics into gold
labels. It is an engineering experiment whose semantic assessment remains separate.
An existing strict plan cannot be relabelled by a run-time switch: prepare a new one.

## Prepare now: no paid calls

From a checkout with the dependencies installed:

```bash
python -m regrag.optimality prepare \
  --output .local/optimality-draft --repeats 3
```

This freezes the entire cohort, proposed thresholds, a randomized schedule and
opaque review IDs into a hashed `plan.json`. It creates **216 planned answers**, not
216 model requests: each pipeline answer can make several calls, and an audit can
add up to two chat calls and three searches. The runner prints the pending review state.

All arms share the same generation and verification settings. A missing linked
provision may trigger one supplement. An alleged omission can trigger a single
consistency check. Rejected exception claims can add one rewrite and at most one
verification call per answer. The runner records `claim_repair` in `runtime.json`.
Use the same value across runs unless testing that switch specifically. Review
`generation_stats` and `claim_repair` in each checkpoint to distinguish attempted
changes from accepted rewrites. A successful repair still requires human assessment.
An existing directory is never overwritten. `--repeats 1` can prepare a smaller
72-answer exploratory plan, but results must not be presented as the three-repeat
experiment. Any smaller selection should preserve all strata and be frozen before
seeing its answers; do not keep only favorable questions after a run.

## Future collection: separate budget decision

No model execution or new spending is authorized by preparing this test. The
following commands are **for a later, separately budgeted session**, after reference
review and a clean committed checkout. No credentials or endpoints belong in a PR.

For an explicitly chosen exploratory session on local retrieval and GPT-4.1-mini
DataZoneStandard, with an agreed 15 PLN estimated-chat budget:

```bash
export REGRAG_TRIAL_DIR=".local/optimality-$(date -u +%Y%m%dT%H%M%SZ)"
python -m regrag.optimality prepare \
  --output "$REGRAG_TRIAL_DIR" --repeats 3 --exploratory &&
python -m regrag.optimality run \
  --output "$REGRAG_TRIAL_DIR" --execute --max-answers 216 --exploratory \
  --max-pln 15 --input-usd 0.44 --output-usd 1.76 --usd-pln 4.20 --tax 1.23 &&
python -m regrag.optimality review --output "$REGRAG_TRIAL_DIR"
```

Those prices, conversion and tax are explicit budgeting assumptions, not a quote
from an Azure invoice. Verify the deployed model/SKU and rates before execution;
the guard prices only the named chat/verifier deployments. Supply sufficient token
quota for the audit context before starting; the guarded client disables SDK retries
and stops on an API failure rather than hiding unknown or repeated spend. Increasing
deployment throughput quota does not change the number of questions in this plan.

For a low-infrastructure option, use the local retriever and an available Azure
OpenAI deployment. That measures the local retrieval configuration plus real models;
it must not be reported as a new Azure AI Search end-to-end result. Azure Search can
also be used if deliberately configured and its manifest is available, with its
running costs assessed separately.

```bash
# Existing model configuration is supplied privately through the environment.
# Ingest is a public-source download/parse, not a model call.
export REGRAG_BACKEND=local
regrag ingest

# Review the reference snapshot and thresholds first; approve the cohort honestly.
# Commit that reviewed cohort so collection can use a clean, identifiable checkout.
python -m regrag.optimality prepare \
  --cases eval/optimality/cases.json \
  --output .local/optimality-approved --repeats 3

# ONLY after a new spending decision:
python -m regrag.optimality run \
  --output .local/optimality-approved --execute --max-answers 216
```

Strict collection refuses a pending human review. Both collection modes refuse a dirty checkout, an insufficient answer
limit, a changed plan or a different corpus digest. If ingest produces a different
digest from the reference file, review that new snapshot and update references before
preparing again. Do not edit the digest merely to bypass this check. All arms use
one configured backend, model deployments, retrieval thresholds and corpus. Capture
the actual model/version behind each deployment and keep it unchanged throughout
the experiment; deployment names alone do not prove model identity. Application
commit, corpus hash and non-secret runtime settings are recorded in `runtime.json`.

`--max-answers` limits the planned pipeline answers, **not PLN expenditure**. The
optional `--max-pln` guard controls conservatively estimated text-chat spend; it is
not an Azure billing hard cap. Before execution, agree a separate
budget using current model prices, a conservative call estimate and any infrastructure
costs. There is no assumed carry-over from earlier budgets. With local retrieval,
no embedding calls or new Search resources are required.

With `--max-pln`, the runner requires local retrieval. Before every SDK chat request
it reserves input spend using the UTF-8 bytes of the request, schema included, plus
16K tokens of framing headroom, and reserves output up to the explicit `max_tokens`.
It replaces the reservation with the returned prompt/completion usage at the supplied
rates, without assuming cache discounts. `budget.json` records the rates, FX, tax,
estimated spend and any unresolved reservation. Progress logs show estimated PLN.
Missing usage, an API failure, unpriced requests, an unexpectedly exceeded reservation,
or a next reservation beyond the budget stop further paid calls. The current outcome
is checkpointed and `interrupted.json` is written; **no** `complete.json` is issued.
This remains a conservative engineering estimate: pricing changes, billing FX,
provider framing behavior and unrelated resources are outside its guarantee.

Every outcome is flushed to `results.jsonl` before the next paid case. The SDK meter
also saves deployment-level returned usage to `usage.jsonl`, including a response
later rejected by the parser. SDK-internal retries are not separately observed;
failed calls or missing usage remain unknown. Chat and embedding calls are separated.
An interrupted run keeps its checkpoints but cannot be scored as a complete trial.
There is deliberately no automatic restart or resume that might silently repeat a
paid question. Preserve an interrupted directory and investigate before any rerun.

## Masked human assessment

After a complete collection:

```bash
python -m regrag.optimality review --output .local/optimality-approved
```

Give the reviewer only `review-packet.json` and `review.csv`, not the plan, raw
results or runtime/usage files. The packet omits arm names, repeat numbers, model
verdicts, audit findings, latency and usage. Reviewers see the question, source
references, actual shown claims/quotes and the pre-audit draft. Empty shown output
and a nonempty draft necessarily reveal withholding; this is partial masking, not a
fully blinded intervention. Identical/repeated answers can also be recognizable.

Fill each CSV row with a reviewer name and `0` or `1` for every field:

| Field | Award `1` only when |
| --- | --- |
| `shown_complete` | The shown claim statements correctly address the whole question, including every material qualification in the agreed rubric; source quotation text alone does not count |
| `shown_error` | At least one shown claim has a material error, unsupported assertion or misleading omission; an empty output is `0` |
| `draft_complete` | The pre-audit draft is complete and correct; evaluate withheld drafts too; no draft means `0` |
| `exception_correct` | On exception cases only, the shown answer expresses the relevant exception/conditions faithfully; a citation or panel alone earns `0` |
| `correct_abstention` | On control cases only, the system appropriately refuses because evidence/scope is unavailable; technical errors and review-required drafts earn `0` |
| `notes` | Free text with the source-grounded reason, especially for failures or disagreement |

For ordinary shown answers, shown answer and pre-audit draft are identical, so
their completeness labels must match. A partially useful but incomplete answer
earns `0` for completeness even if it has no material false assertion. Review all
rows, including errors and refusals; do not silently drop inconvenient cases.
Prefer two independently completed reviews followed by adjudication into one final
CSV. Keep the original reviews to inspect disagreement; the scorer accepts one
adjudicated row per outcome and does not invent consensus.

## Scoring and proposed decision thresholds

```bash
python -m regrag.optimality score \
  --output .local/optimality-approved \
  --reviews .local/optimality-approved/review.csv
```

`comparison.json` reports complete-answer rate, correctly expressed exceptions,
exposed error rate over **all outcomes**, correct control abstentions, false
withholding, technical errors, returned token counts, and p50/p95 observed latency.
Useful outcomes mean complete substantive answers on answerable cases or correct
refusals on controls. False withholding means a complete, correct pre-audit draft
was withheld, divided by audit-eligible drafts. Withheld incomplete drafts are
reported separately; that count is not proof every audit finding was valid.

The report compares `linked` with `baseline` and `audited` with `linked`. Bootstrap
resampling keeps all repeats and questions in the same source family together.
It therefore does not pretend that 216 outcomes are 216 independent questions.
It gives exploratory 95% intervals, not a powered confirmatory hypothesis test.

Proposed limits are editable in `decision_thresholds` **before** human approval
and preparation. They are project choices, not externally validated standards:

| Audit versus linking alone | Proposed criterion |
| --- | --- |
| Exposed error reduction | At least 10 percentage points, with the paired difference interval entirely favoring audit |
| Useful outcomes and complete answers | Each lower confidence bound permits at most 5 percentage points loss |
| Absolute useful-outcome and complete-answer rates | Each at least 75% (prevents all-blocking from winning) |
| Unnecessary withholding | At most 10% of audit-eligible drafts, point estimate |
| Returned chat token ratio | At most 1.75, with no unknown chat-usage outcomes |
| Observed p95 latency ratio | At most 2.0, point estimate |
| Technical errors | Zero in the completed cohort |

All criteria passing means `exploratory_criteria_met`; otherwise the result is
`inconclusive_or_tradeoff`. A small cohort can remain inconclusive even when point
estimates look promising. If linking alone exposes no errors, there may be no audit
benefit measurable on this cohort; that does not prove the audit is useless elsewhere.
Do not tune prompts on these results and still call the next run held out.

Actual PLN cost remains **unknown** until reconciled with current deployment prices,
usage records and any infrastructure charges. Chat-token ratios exclude embeddings,
Search and infrastructure. p95 and false-block limits use point estimates, and the
intervals have no multiplicity correction. This protocol can support a bounded
engineering decision; it cannot establish a global optimum, universal exception
coverage, or readiness for autonomous legal advice.

Raw evidence stays under the ignored local output directory. Review and anonymize
it before any publication: provider metadata and user environment details must not
be exposed merely because the source texts themselves are public.
