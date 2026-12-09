# Prospective answer-fidelity review

Status: the frozen cohort was executed on 8 December 2026 with local retrieval and
Azure GPT-4.1. After two bounded corrections, the final regression on the same seen
cases passed expected citations 12/12 and control refusals 4/4, with no technical
errors. **Human source-fidelity review was not performed.** See the
[run summary and limitations](../evidence/fidelity-2026-12-08-summary.md).

The [HTML review form](reviews/Regulatory_RAG_Human_Review_2026-12-08.html) contains
25 shown and one rejected claim with full quotations and reference context. Download
it and open it locally; GitHub displays the source. It starts with blank scores,
hides verifier verdicts and exports review JSON. It is an optional future review
packet, not evidence that a human assessment has been completed. The procedure below
is retained for anyone choosing to conduct that assessment.

No human reviewer is currently assigned. A future review must identify its actual
reviewer separately from the model verifier. A review by the project author is not
independent external expert validation. Do not describe the current automatic
results as externally validated or as a legal compliance assessment.

## Frozen questions

[Sixteen new questions](../eval/fidelity-2026-12-01.json): twelve answerable cases
across all seven sources and four abstention controls. English and Polish prompts
target actors, modality, conditions, exceptions, table-row attribution, completeness
across multiple units, and the difference between original and consolidated acts.

SHA-256 of the UTF-8 question file:
`80e6cb35dfed42ecba3d78e80f1aefae9cf68567928410563c181db2cec10135`.

Questions were written before any new model run, without repeating development-set
question strings. Their source passages and failure categories overlap earlier
development work. They are assistant-authored prospective cases, not an external
held-out benchmark. `review_focus` is an author's checklist, not an expert-approved
gold answer. Source-locator hits accept any listed unit; the human must assess
whether the answer covers all necessary parts, especially HF04.

Do not tune prompts, thresholds, guards, locators or questions against the first
answers and then report the rerun as an untouched validation set. Keep the original
run; fixes need a separately identified follow-up cohort.

For a regression run after inspecting earlier answers, add
`--follow-up-of <earlier-run-directory>`. The new freeze links to the earlier run
and labels the cohort as follow-up regression rather than unseen validation.

## Run on an existing Azure OpenAI deployment

Use the current application code. Install the project and authenticate
with the Azure account that has access to the existing model deployment:

```bash
pip install -e ".[dev]"
az login
export AZURE_OPENAI_ENDPOINT="https://<existing-resource>.openai.azure.com/"
export AZURE_OPENAI_CHAT_DEPLOYMENT="<existing-chat-deployment>"
export REGRAG_VERIFY_CLAIMS=true
export REGRAG_CLAIM_POLICY=strict
export REGRAG_BACKEND=local
python scripts/run_fidelity_review.py
```

This option uses local TF-IDF retrieval and the existing Azure model for generation
and verification; it does not validate the Azure Search backend. It makes billable
model calls but creates no Azure resources. Each answerable case can use generation
and verification; controls may call the model if retrieval returns evidence.
There is no enforced monetary cap. Use an existing suitable deployment rather than
provisioning a new Search/Container Apps stack for this run.

To test the deployed retrieval backend instead, retain the existing Azure backend
configuration (`AZURE_SEARCH_ENDPOINT`, embedding deployment, storage URL and
`REGRAG_BACKEND=azure`) and run the same script. Azure's manifest must match the
local reference-corpus digest before any evaluation question is sent.

The working tree must be clean so the application commit identifies the code being
tested. Output uses a new `.local/fidelity-<UTC timestamp>/` directory and never
overwrites earlier answers or human ratings. It contains:

- `freeze.json`: application commit, case hash, corpus hash, source editions,
  deployment names, thresholds and relevant package versions, captured before
  questions are sent. Resolved model versions are explicitly marked unrecorded.
- `cases.json`: the exact case-file bytes used.
- `eval-*.json` and `eval-*.md`: actual answers, rejected claims and technical results.
- `review.md`: questions, shown/rejected claims, verbatim quotations and the frozen
  reference context. Model verifier verdicts are hidden to reduce reviewer anchoring.
- `claims-review.csv` and `answers-review.csv`: blank human ratings for actual rows.

The script has a preparation-only mode:

```bash
python scripts/run_fidelity_review.py --prepare-only
```

That exports the questions and source context, **without answers or semantic scores**.
It needs a local corpus or access to the official sources. The CI snapshot used for
preparation is identified in the [validation record](../evidence/pr10-follow-up-2026-12-01.md).

## Review before reading verifier verdicts

For every shown and rejected claim, select `supported`, `partial`, `unsupported`
or `unclear`. Check actor, modality, conditions, exceptions and additions separately
(`ok`, `problem`, `unclear` in the CSV columns) and explain any problem with a source
locator. `partial` means a material qualification or scope limitation is missing;
`unsupported` means contradiction or no support. Never count `unclear` as a pass.

Then grade the whole answer: `complete`, `incomplete` or `unclear`. A set of supported
claims can still omit a necessary exception or part of the requested answer.
For controls and unanswered answerable cases, assess abstention as `justified`,
`unjustified` or `not_applicable`. A technical error is not an abstention pass.

Only after recording human ratings, compare with the raw verifier labels. Report
fully supported shown claims / all shown claims, partial and unsupported counts,
unjustified rejections, answer coverage, abstentions, unclear ratings and technical
errors separately. Do not substitute retrieval recall or a model's `supported`
label for human fidelity. Keep the first raw outputs unchanged.
