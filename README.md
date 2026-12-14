# Regulatory RAG Assistant v3

A research assistant that answers questions about the EU AI Act, DORA, NIST AI
frameworks and the GPAI Code, with each statement shown next to its source quotation.
v3 adds exceptions from other provisions and shows the reader when an answer leaves one out.

## What happened in the Azure test

**The full Azure test passed on 11 December 2026: 38 test cases and a web API check,
with no technical errors. Answers still need source review.**

| What we checked | Observed result |
| --- | --- |
| Did the pilot and guidance answers cite the expected source? | **18/18** |
| Did the assistant refuse the four control questions? | **4/4** |
| Did exception linking bring the expected exception into the model's evidence? | **8/8**, compared with **2/8** when linking was off |
| Did the generated answer itself cite the expected exception? | **4/8**, compared with **1/8** when linking was off |
| Could the reader see the exception, either in the answer or in the source-text panel? | **8/8** in both arms |
| Did the deployed web app return an answer with citations and the exception check? | **Yes** |

The 38 cases include the same eight exception questions tested with linking on
and off, plus 10 pilot and 12 guidance cases. The warning panel remains active in
both arms.

**What worked:** linking put all eight expected exceptions in front of the model.
The app also exposed uncited exceptions to the reader instead of silently hiding them.

**What still needs work:** four of those eight answers did not cite the expected
exception themselves. Some shown statements still have scope or wording concerns,
and the verifier sometimes rejects statements for questionable reasons.
Passing this test does not mean every answer is complete or correct.

### Example from the saved run

**Question:** What technical documentation must providers of general-purpose AI
models prepare for the AI Office and downstream providers?

**Observed answer, summarized:** the assistant cited the documentation duties in
AI Act Article 53(1)(a) and (b), then included the Article 53(2) exception for
qualifying free and open-source models and kept the counter-exception for models
with systemic risks. The same answer also contained a wrong Article 54(6)
statement: it presented the exemption from appointing an authorised representative
as an exemption from preparing technical documentation. The model verifier labelled
it supported; a source-anchored rule added after this run now rejects that substitution.

[Read the saved answers and source quotations](evidence/model-runs/2026-12-11/azure-acceptance-anonymized/exceptions-linking-on/eval-20261211T154420Z.md) ·
[Result analysis and remaining issues](evidence/v3-azure-acceptance-result-2026-12-11.md) ·
[All anonymized test outputs](evidence/model-runs/2026-12-11/azure-acceptance-anonymized/)

Built with Python, FastAPI, Azure OpenAI and Azure AI Search, with Bicep deployment
configuration. Continues [v2](https://github.com/JeanneBM/regulatory-rag-assistant-v2).
Research support; independent human fidelity review remains open.

## Follow-up on known errors

The saved-output replay now blocks the captured scope, modality, joint-condition
and sentence-qualification errors. The verifier also performs one fresh check when
the statement retains a source condition verbatim or in close paraphrase.
The verifier must still check all five dimensions. Eight new development questions and their source
excerpts are frozen for later evaluation.

[What was fixed, replay results and what remains unmeasured](evidence/v3-offline-closure-2026-12-11.md).
The Azure results above remain the historical measured run, before these changes.

An answer-level follow-up now verifies an obligation together with exceptions stated
by sibling claims on the same source unit. Under strict model verification, a supported
joint statement replaces its parts; otherwise their previous decisions are retained.
[Offline replay on the 216 recorded trial outcomes](evidence/answer-level-replay-2026-12-14.json)
identifies rule-passing merge candidates; it does not measure fresh model acceptance
or resolve the optional audit's false alarms.

### Bounded exception completion and repair

- **Missing citation.** A short draft can omit a linked exception too. One supplement
  may add up to two uncited provisions from the supplied excerpts. An invalid or
  overlong supplement leaves the original draft intact. Coverage warnings still apply.
- **Disputed omission.** For a verbatim source fragment reported as missing, an
  exact match or close English paraphrase can trigger one batched consistency check.
  The heuristic requires at least four distinct content words, 85% overlap and
  retention of polarity words. Overlap alone cannot approve a statement.
- **Rejected claim.** With model verification enabled, one call can rewrite eligible
  claims from up to three provisions in the draft. Points in one EU paragraph share
  a slot, so a fourth point can still be considered. Each keeps its own citation. The
  model receives the source text and the reason for rejection, including any
  joint verdict. Rewrites face the original rules and at most one batched model
  check. Only individually supported rewrites replace rejections. An unsuccessful
  repair leaves the prior decision in place. Set `REGRAG_CLAIM_REPAIR=false`
  to disable rewrites independently of supplementation and consistency checks.

The [December 14 offline replay](evidence/exception-checks-offline-2026-12-14.md)
covers the follow-up to PR #18. Two incorrect nested references are now blocked.
A disputed addition can use the same single recheck when the verifier explicitly
reports quoted wording as absent and both texts contain it. For a narrowly defined
English obligation and exclusion, the repair can send both source sentences
directly to verification. An actor error on a voluntary code exception can also
enter the bounded rewrite batch once per source unit.

For short English EU provisions, strict model verification can check a single
source sentence when the draft splits a best-effort duty from the factors it
must consider. Only a supported candidate can replace those claims. The report
keeps the original statements in `merged_from` and marks `merge_strategy` as
`qualified_sentence`. A Code exception rejected for both actor and additions
can now enter the same bounded rewrite as an actor error alone.
[Offline checks for P01 and E07 and the separate X03 model run](evidence/scoped-verification-2026-12-14.md)
document which paths were exercised.

For English questions about the conditions of an exception in a named,
nested GPAI Code recital, the assistant can extract a complete subpoint
together with its introductory acknowledgement. The model checks relevance
before the usual support check. The reader keeps the full page as evidence.
This requires an unambiguous, self-contained item on one page.
In [three live E07 trials with local retrieval](evidence/recital-scope-2026-12-15.md),
each answer kept both conditions and the signatories’ acknowledgement,
with no added statements from other pages. These trials repeated one question.

Evaluation reports distinguish a citation to any part of an exception from
citations to all required units. For acceptance, each required unit must be
cited or shown with its source text. The [December 14 exploratory run](evidence/final240-2026-12-14.md)
used local retrieval and predates the change to count repair slots by provision.
The new selection rule has only been checked offline. Reference review is pending.

## Additional exception review (optional)

An optional second check searches for exceptions independently of the linker. If
it finds a missing qualification, is uncertain, or cannot complete the review,
the draft answer is withheld. A result finding no omission applies only to the
searched evidence; other exceptions may exist.

This mode is off by default because it adds model and search calls. The Azure
acceptance results above predate this change.
[Behavior, configuration and limitations](docs/additional-exception-review.md).

A [three-arm comparison protocol](docs/optimality-comparison.md) is prepared to
measure the audit's safety, usefulness, token and latency trade-offs. Its 24-question
draft has source references and provisional rubrics. Human review remains pending.
In an exploratory local-retrieval run at `55076a8`, the audit variant returned
38 of 54 answerable trials, below the 75% completeness threshold even if all 38
were correct. This run predates the new completion and repair changes. Offline preparation makes no model calls.
An explicit exploratory mode can collect answers while preserving the pending
reference-review status. An optional per-request spending guard records estimated
chat cost and stops further calls when its budget reservation cannot fit.

<details>
<summary>How exception linking works and earlier development results</summary>

### What v3 adds: exceptions in other provisions

**The problem.** v2 checks each statement against its own quotation. A statement can be
fully supported and the answer still mislead, because the exception sits in another
citable unit. Asked which technical documentation providers of general-purpose AI models
prepare, v2 retrieved AI Act Article 53(3) and 53(1), points (a), (b) and (d), in all three
pilot runs, but never Article 53(2), which exempts qualifying open-source models from points
(a) and (b). The model never saw the exception, so no citation check could catch the omission
([v2 pilot review](evidence/eval-20261113T115349Z-review.md)). For the GPAI Code example the
scope page was retrieved and the exception was still left out.

**What v3 does.**

1. **Link at import** ([exceptions.py](src/regrag/exceptions.py)). Every EU unit is scanned for
   "By (way of) derogation from …", "… shall not apply" / "does not apply", "exempt(ed) from …"
   and "Notwithstanding …" with an explicit reference: "paragraph 1, points (a) and (b)",
   "Articles 5 to 15", "point (a) of Article 53(1)", "this Article", "the first subparagraph".
   Each unit records `exception_to` and `exceptions`. References to other acts and act-wide
   exclusions ("This Regulation does not apply to …") are not linked; references that resolve
   to nothing are reported. PDF guidance has no machine-readable references, so a source can
   declare a **scope link** that the import verifies on the page: the GPAI Code Transparency
   chapter says on page 4 that it applies "without prejudice to the exception laid down in
   Article 53(2) AI Act", so all its pages are linked to that unit.
2. **Retrieve linked exceptions.** After search, exceptions linked to the retrieved units are
   appended whatever their rank, per provision (the eight points of DORA Article 16(1) arrive
   together) and including counter-exceptions (the profiling rule after AI Act Article 6(3)).
   Default: up to four provisions (`REGRAG_MAX_LINKED_EXCEPTIONS`, 0 switches linking off).
   Works for local TF-IDF and Azure AI Search (lookup by key).
3. **Generate with the relation visible.** The model sees which excerpt is an exception to
   which, is told to state each one in a separate claim cited to the exception, and gets up
   to two extra claims for that. Each claim is still verified against its own quotation.
4. **Check exception citations.** After verification, follow the full chain of exceptions
   linked to cited units, including counter-exceptions even when the answer omits their
   parent exception. Every linked unit needs a citation: one point of DORA 16(1) cannot
   cover the other seven. Partly cited provisions keep their full text in
   `exception_check.missing`, with `uncited_unit_ids`. The web UI reports how many
   points were cited and flags zero citations or unavailable source text. Fully cited
   provisions retain their labels in `covered` and unit IDs in `covered_details`.
   Reviewers still need to check relevance and semantic completeness.
5. **Measure it.** Cases can list `expected_exceptions`. Reports count expected exceptions
   retrieved, cited at least once, cited in full, and cited or shown to the reader. They list the
   search results and the linked exceptions that were added, so a miss can be traced to
   retrieval or to generation. Abstentions stay in the denominator; partial citations
   only count as cited-or-shown when the remaining source text is displayed.
   [eval/exceptions.json](eval/exceptions.json) has eight such cases.

**Results on the real corpus** (live-ingest CI, retrieval only, no model calls): with linking
off, none of the eight exception cases has its exception in the evidence; with linking on,
all eight do. Details: [evidence/v3-exception-links-2026-12-09.md](evidence/v3-exception-links-2026-12-09.md).
The first model-backed run is recorded in the [10 December analysis](evidence/v3-model-run-2026-12-10.md).
It failed acceptance. The [retained focused runs](evidence/model-runs/README.md) confirm
that the length errors and recorded keyword rejections no longer occur on those four
cases. These historical focused runs are separate from the full Azure acceptance reported above.
The [Azure test runbook](docs/azure-v3-test-runbook.md) covers the full suite.
The [10 December coverage regression checks](evidence/v3-exception-coverage-2026-12-10.md)
cover counter-exception warnings, partial citations and abstention-safe acceptance criteria.

</details>

## Web interface

![Regulatory RAG Assistant web interface with a question field, source selector and Azure hybrid-search backend](docs/images/regulatory-rag-web-ui.png)

## Documents and example questions

**What can I ask this assistant?** Questions about the imported EU regulations,
AI risk frameworks and GPAI Code chapters. It retrieves official excerpts and,
when a model is configured, uses them to generate cited answers.

| Document | What it covers | Example question |
| --- | --- | --- |
| **EU AI Act** | AI regulation, including prohibited practices, requirements for high-risk systems and transparency. | “What transparency obligations apply to chatbots under Article 50?” |
| **DORA** | Digital operational resilience in the financial sector: ICT risk management, incidents, testing and third-party risk. | “What does Article 6 say about the ICT risk management framework?” |
| **NIST AI RMF 1.0** | Voluntary AI risk management through GOVERN, MAP, MEASURE and MANAGE. | “How do the four core functions support AI risk management?” |
| **NIST AI 600-1: GenAI Profile** | Generative AI risks and suggested actions, including confabulation, information security and evaluation. | “What does action MS-2.5-003 recommend about checking sources and citations?” |
| **GPAI Code — Transparency** | Technical documentation and information for downstream providers of AI systems. | “What information do signatories provide to downstream providers?” |
| **GPAI Code — Copyright** | Copyright policies and identification of rights reservations when collecting training data. | “How do signatories respect rights reservations expressed through robots.txt?” |
| **GPAI Code — Safety and Security** | Assessment and mitigation of systemic risks for general-purpose AI models with systemic risk. | “What Safety and Security Framework do signatories adopt under Commitment 1?” |

**Are all these documents law?** AI Act and DORA are EU regulations. NIST documents
are voluntary guidance; the GPAI Code is a voluntary compliance instrument with
commitments for signatories. Answers should preserve these distinctions.

These are example research questions, not guaranteed successful answers. The corpus
uses the editions listed below. The [full seven-source Azure evaluation](evidence/azure-full-evaluation-2026-11-25.md)
is complete: 22 cases, expected-source retrieval/citations 18/18 and correct abstentions 4/4.
Statement-level source assessment still finds semantic errors; these results do not establish fully faithful answers.
Without model configuration, the local application returns excerpts only.

## Project status

The latest v3 result is shown above. The dedicated Azure lab was removed after
the test. Saved outputs can be reviewed without redeploying or making model calls.

<details>
<summary>Earlier v2 results and historical validation</summary>

**v2 results (inherited; not re-run with v3):**

| Component | Validation |
| --- | --- |
| Local GPT-4.1 regression and review packet | 8 December 2026: after targeted fixes, 12/12 expected source citations, 4/4 control refusals, zero technical errors. Same previously seen questions; 25 shown and one rejected claim have no human fidelity ratings. 231 offline tests passed. [Results and limitations](evidence/fidelity-2026-12-08-summary.md) · [Optional HTML review form](docs/reviews/Regulatory_RAG_Human_Review_2026-12-08.html). |
| Full seven-source Azure evaluation | 25 November 2026: both full sets executed and reviewed, 22 cases; retrieval, first rank and post-verification citations 18/18, correct abstentions 4/4, zero technical errors. Real Azure Search and OpenAI via the CLI. [Results](evidence/azure-full-evaluation-2026-11-25.md) · [Aggregate JSON](evidence/azure-full-evaluation-2026-11-25.json). |
| Claim fidelity | Assistant source assessment of all 62 statements: of 58 shown, 46 supported, 11 partial and 1 wrong; three justified rejections and one false rejection. All shown statements had model-supported labels. Strict semantic fidelity is not passed; missing conditions and the GPAI02 recipient/signatory error remain explicit limitations. [Full assessment summary](evidence/azure-full-evaluation-2026-11-25.md). |
| Reference-qualifier confirmation | 158 offline tests and lint passed; SCOPE01 then passed in real Azure on 25 November at 19:13 UTC: expected unit first and cited 1/1, both assertions source-supported, zero rejections or technical errors. This confirms the narrow rule correction separately from the 22-case cohort. [Live results](evidence/reference-scope-azure-2026-11-25.md) · [Offline checks](evidence/qualifier-scope-regression-2026-11-25.json). |
| Final Azure web smoke | After reported deployment completion on 25 November, two user screenshots show a cited Article 54(3)(a) answer and retrieval-gated abstention for an unrelated question, both with All sources. The abstention capture contains no previous answer cards. Functional UI smoke passed. On 8 December, an operator CLI inventory returned no Azure AI Search services in the active subscription; other resources and costs were not checked. [Search inventory](evidence/azure-search-inventory-2026-12-08.md). [Final observations](evidence/azure-final-web-smoke-2026-11-25.md) · [Initial smoke](evidence/azure-web-smoke-2026-11-25.md). |
| Historical local regression | 24 November 2026: 140 tests, lint, locked-dependency audit, UI regression and seven-source API smoke passed. Local retrieval was 8/8 for EU articles and 9/10 for guidance locators. These are historical local results; see the later Azure run and review above. [Local evidence](evidence/final-local-validation-2026-11-24.json) · [Final session in Git Bash](docs/final-validation.md). |
| Additional AI guidance | Live local import and retrieval evaluated on 24 November 2026; 9/10 expected source locators retrieved, 6/10 ranked first and 2/2 controls without evidence. These new-source results do not establish model answer quality or Azure integration. [Evidence](evidence/ai-guidance-validation-2026-11-24.md). |
| CLI pilot | Completed on 13 November 2026 with local TF-IDF retrieval and Azure OpenAI `gpt-4.1-nano`. The expected article ranked first for 8/8 answerable questions and appeared in citations for 7/8 after verification. Both controls correctly abstained, with zero execution errors across all ten questions. |
| FastAPI and web UI | Local browser smoke test passed for a cited response and an abstention. Both questions also passed through the deployed Azure API with hybrid Azure AI Search and Azure OpenAI. See the [deployment and test manual](evidence/web-validation-manual.md). |

The [final pilot review](evidence/eval-20261113T130444Z-review.md) records two important outcomes: verification rejected an unsupported exception in A02 and accepted an overgeneralised claim about DORA's simplified framework in D02. Claim support still requires manual review.

The official-source import covered 113/113 AI Act and 64/64 DORA articles across 1,478 citable units, as recorded in the [pre-deployment report](evidence/azure-stack-validation-2026-11-12.md). V2 builds on the [v1 pilot](https://github.com/JeanneBM/regulatory-rag-assistant/blob/main/evidence/regulatory-rag-validation-2026-11-09.md) with point-level quotations and claim-support verification. The tool supports research. It does not give legal advice or assess compliance.

</details>

## Retrieval quality gate and prompt-injection guard

Two controls that do not need a model call, so they run on every pull request.

**Quality gate.** `regrag gate` measures recall@1/3/5/8, MRR and the share of unrelated control questions that return no evidence, over `eval/pilot.json` and `eval/ai-guidance.json`. It applies the same prompt-injection guard as the answer pipeline before measuring usable evidence, compares the results with `eval/gate-baseline.json`, and exits 1 if any metric is lower. A missing baseline is an error unless `--update-baseline` was explicitly requested. `--compare` adds a table of TF-IDF, BM25 and reciprocal-rank-fusion retrieval on the same cases (lexical, offline; it does not rank Azure semantic reranking or vectors). `--update-baseline` records the measured values as new floors, a deliberate change that shows up in the diff. The `rag-gate` CI job imports the corpus, runs the gate and writes the table to the job summary.

All six committed floors were measured after filtering on the retained seven-source corpus from the 1 December CI run: recall@8 17/18, MRR 0.8444, and 3/4 controls without usable evidence. The baseline records the corpus digest. These are development regression thresholds, not production-readiness targets. See the [follow-up validation](evidence/pr10-follow-up-2026-12-01.md).

**Injection guard.** Retrieved excerpts are untrusted. Before generation, `regrag.guard` removes excerpts matching narrow injection rules (instruction override, role hijack, prompt leak, chat-template tokens, exfiltration links, hidden Unicode). The answer lists them under `quarantined_evidence` (id and rule only, the payload is not echoed); if every excerpt is quarantined the assistant abstains without calling the model. `regrag guard-scan` lists what the rules flag in the local corpus, so false positives (for example NIST text that describes prompt injection) can be reviewed and allow-listed. Tests cover a keyword-stuffed poisoned unit that wins retrieval and show that its payload never reaches the model request.

Limits: pattern rules stop common payloads, not paraphrased or foreign-language attacks. The 1 December CI import and the subsequent retained-corpus check both scanned 1,645 real units without flags; synthetic poisoned-unit regressions also pass. This does not establish resistance to all attacks, and the new guard has not been validated against Azure.

**Answer-fidelity cohort:** the [16 frozen questions](docs/fidelity-review-2026-12-01.md) were executed, corrected and rerun as regression on seen cases. The final automatic run passed citation/refusal checks; [results and limitations](evidence/fidelity-2026-12-08-summary.md) keep this separate from semantic fidelity. Human source review was not performed. The [optional HTML review form](docs/reviews/Regulatory_RAG_Human_Review_2026-12-08.html) contains blank ratings and can be downloaded and opened locally for a later review.

## NIST AI RMF 1.0

The default import also fetches the official [NIST AI 100-1 PDF](https://doi.org/10.6028/NIST.AI.100-1), version 1.0 (January 2023). This is **voluntary guidance, not EU legislation**. Source type and version travel through retrieval, generation, verification and citations. A rule rejects explicit mandatory wording for NIST claims; descriptive prerequisites such as governance requiring attention are sent to the model for semantic review.

```bash
regrag ingest
regrag ask "How does the framework describe GOVERN, MAP, MEASURE and MANAGE?" --act NIST_AI_RMF
```

The CLI, API `act` filter and web source selector accept `NIST_AI_RMF`. The importer preserves the original PDF bytes and SHA-256, validates the 48-page version and extracts page-addressable units with `#page=N` citation links. Page numbers refer to PDF viewer pages, not printed page numbers. Missing text, unexpected content types, redirects or a failed import leave the active corpus unchanged. Page-based extraction can split tables across pages; claim support still needs review.

Existing local corpora are refreshed automatically when a source is absent or the exception linker version changes. Azure requires deploying this code and rerunning the ingest job to build the new versioned index (schema v3, which adds the exception link fields). No Azure deployment or model evaluation is implied by local validation. See [NIST validation](evidence/nist-ai-rmf-validation-2026-11-19.json).

## Additional AI guidance

| CLI/API source filter | Official document | Edition and status |
| --- | --- | --- |
| `NIST_GENAI` | [NIST AI 600-1: Generative AI Profile](https://doi.org/10.6028/NIST.AI.600-1) | July 2024; voluntary guidance, 64 PDF pages |
| `GPAI_TRANSPARENCY` | [GPAI Code: Transparency](https://ec.europa.eu/newsroom/dae/redirection/document/118120) | Final, 10 July 2025; 6 PDF pages |
| `GPAI_COPYRIGHT` | [GPAI Code: Copyright](https://ec.europa.eu/newsroom/dae/redirection/document/118115) | Final, 10 July 2025; 6 PDF pages |
| `GPAI_SAFETY_SECURITY` | [GPAI Code: Safety and Security](https://ec.europa.eu/newsroom/dae/redirection/document/118119) | Final, 10 July 2025; 43 PDF pages |

The [Commission's source page](https://digital-strategy.ec.europa.eu/en/policies/contents-code-gpai)
identifies the Code as a voluntary compliance instrument for general-purpose AI model
providers. Commitments refer to signatories; the Safety and Security chapter concerns
models with systemic risk. These instruments are not additional EU regulations.
The source type and edition are carried into model inputs, citations and evaluation reports.

The new PDF editions are pinned by reviewed SHA-256 values, page counts and document
markers in `sources.py`. Import rejects changed bytes and redirects. The Commission's
PDF endpoints currently send a nonstandard MIME header; the importer checks the PDF
signature and exact reviewed hash rather than trusting that header. Downloads are
bounded while streaming, and original PDF bytes are preserved. Text is Unicode NFKC
normalised for retrieval; quotations use that extracted text, with original viewer-page
links. Tables can still span pages; a page hit is not proof of answer correctness.

```bash
regrag ingest
regrag ask "What does the profile say about confabulation?" --act NIST_GENAI
regrag ask "How are rights reservations handled?" --act GPAI_COPYRIGHT
regrag eval --cases eval/ai-guidance.json --retrieval-only
```

Existing local corpora refresh when any registered source is missing. Azure needs an
updated application image and a successful ingest before these source filters work.
See the [completed full Azure evaluation and remaining limitations](evidence/azure-full-evaluation-2026-11-25.md).
The [earlier local baseline](evidence/ai-guidance-validation-2026-11-24.md) is retained for comparison.

## Architecture

```mermaid
flowchart LR
  EU["EU Publications Office (Cellar)<br/>official XHTML<br/>AI Act 32024R1689 · DORA 32022R2554"]
  NIST["NIST AI RMF and GenAI Profile: official PDFs"]
  GPAI["EU GPAI Code: three official chapter PDFs"]
  subgraph RG["Azure resource group"]
    JOB["Container Apps Job<br/>weekly import"]
    BLOB[("Blob Storage<br/>raw source snapshots · parsed corpus · manifest")]
    SEARCH[("Azure AI Search<br/>BM25 + vector + semantic ranker<br/>versioned index behind an alias")]
    AOAI["Azure OpenAI<br/>text-embedding-3-small · gpt-4.1-mini"]
    WEB["Container App<br/>FastAPI API + web UI"]
    APPI["Application Insights<br/>OpenTelemetry traces"]
  end
  USER((User)) -->|HTTPS| WEB
  EU --> JOB
  NIST --> JOB
  GPAI --> JOB
  JOB -->|content-addressed snapshots| BLOB
  JOB -->|embed units| AOAI
  JOB -->|build index, swap alias| SEARCH
  WEB -->|hybrid query| SEARCH
  WEB -->|answer, then verify claims| AOAI
  JOB & WEB --> APPI
```

| Azure service | Role | Security defaults |
| --- | --- | --- |
| Azure OpenAI (AI Services) | `chat` (gpt-4.1-mini) for answers and claim verification; `embedding` (text-embedding-3-small) | `disableLocalAuth`, Entra ID only |
| Azure AI Search (Basic) | Hybrid BM25 + HNSW vector search, semantic reranking, one index per corpus snapshot behind the `regrag` alias | `disableLocalAuth`, RBAC only |
| Blob Storage | Raw official XHTML (SHA-256 named), parsed corpora, `active.json` manifest, eval reports | Shared keys and public access disabled, versioning, soft delete |
| Container Apps | Web app (scale to zero) and a scheduled job that imports every Monday | Optional IP allowlist, HTTPS only, non-root image |
| Container Registry | Image built remotely by `azd` | Admin user disabled, pull with `AcrPull` |
| Log Analytics + Application Insights | Traces with status, scores, claim labels, tokens, latency | App Insights local auth disabled |
| Managed identities | `id-web` (read-only) and `id-ingest` (write) | Least-privilege data-plane roles, see [rbac.bicep](infra/modules/rbac.bicep) |
| Cost Management budget (optional) | E-mail alerts at 80 % actual and 100 % forecast spend | |

**Azure resource inventory — 25 November 2026**

![Azure Portal inventory of the 12 resources provisioned for the Regulatory RAG Assistant lab](docs/images/azure-resource-inventory-2026-11-25.png)

Snapshot of the **12 lab resources** before cleanup: Container Apps (web app,
environment and import job), ACR, Azure OpenAI/Foundry, Azure AI Search, Storage,
two managed identities, Application Insights, Log Analytics and the Smart Detection
action group.

## How an answer is built

1. **Import.** The job asks Cellar for each CELEX resource with `Accept: application/xhtml+xml` and `Accept-Language: eng`. Every redirect is upgraded to HTTPS and pinned to `publications.europa.eu`. EUR-Lex pages answer scripts with a WAF challenge, so they are only used as citation links. Any HTTP error, foreign redirect, unexpected content type or missing article stops the import.
2. **Citable units.** The parser reads the Official Journal layout, including the two-cell tables used for points. Each unit is one numbered paragraph, or a paragraph's lead-in plus one point with all its sub-points, for example *AI Act Article 5(1), point (c)* with conditions (i) and (ii). Chapter headings, annexes, signatures and recitals are excluded. Every article from 1 to N must be present. **(v3)** Exception links are computed over the whole corpus and stored on every unit; a declared PDF scope link that no longer appears on its page, or points to a missing unit, stops the import.
3. **Index.** Units are embedded and uploaded to a new index named after the corpus digest, the embedding deployment and the schema version. The alias moves only after every document has been counted. An unchanged corpus re-uses its index, so the weekly import costs no embeddings. The previous index is kept for rollback, and older ones are deleted.
4. **Retrieve.** A hybrid keyword and vector query, filtered by act if requested, is re-ranked by the semantic ranker. The assistant abstains without calling the model when no result reaches the reranker threshold. The threshold is a provisional 1.2 out of 4 that needs calibration. **(v3)** Exceptions linked to the results are then appended, marked `linked_exception`. A linked exception can come from another source than the act filter, for example AI Act Article 53(2) for a GPAI Code question.
5. **Generate.** Azure OpenAI selects an excerpt ID for each statement from a strict schema.
   The application attaches the full quotation from the selected unit and removes internal
   IDs. The budget is four ordinary statements plus up to two for linked exceptions.
   The JSON field `generation_stats` records supplement calls, failures and length repairs.
6. **Verify.** Rules check numbers, references, scope, qualifiers and legal force where
   applicable. Registered edition years are allowed. The model checks actor, modality,
   conditions, exceptions and additions. A failed check rules out a supported verdict.
   Under strict model verification only supported claims are shown. The report preserves
   `merged_from` for joint statements, `repaired_from` and `repair_reason` for accepted
   rewrites, and `repair_attempt` for rewrites rejected by verification.
   [Completion and repair limits](#bounded-exception-completion-and-repair) apply before
   the coverage check. If no claim survives, the assistant abstains.
7. **Check exception citations (v3).** Traverse linked exceptions and counter-exceptions from the cited units. Every linked unit needs its own citation for its provision to be covered. `exception_check` (`complete`, `incomplete` or `none`) reports citation coverage, not semantic completeness. Missing or partly cited provisions retain their full text, `uncited_unit_ids`, source link and whether a claim about them was rejected by verification. Missing source text remains a warning.

Truncated, filtered or refused model replies, malformed output and verifier inconsistencies are errors, never abstentions. The verifier is itself a model, so it reduces partial-support errors without eliminating them. Manual review remains part of the evaluation.

## Quick start (local, no Azure resources)

Python 3.11+:

```bash
python -m venv .venv && source .venv/bin/activate   # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[local]"
regrag ask "What does DORA say about the ICT risk management framework?" --act DORA
regrag serve        # http://127.0.0.1:8000
```

The first command downloads both EU acts, both NIST PDFs and all three GPAI Code chapters automatically into `.local/`. No manual download is needed. Without Azure configuration the local backend uses TF-IDF and returns evidence only (`retrieval_only`). To generate answers locally, set `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_CHAT_DEPLOYMENT` (see [.env.example](.env.example)) and run `az login`.

Explicit local EU references also resolve numbered definition points such as AI Act
Article 3(1), and lists such as Article 5(1), points (a) and (b). Results are ranked
within the requested provision before applying `top_k`. See the
[locator and scope regression checks](evidence/local-locator-scope-2026-12-08.md).
For recognised literal definition questions, local retrieval prioritises explicit
"term refers to/means/is defined as" sentences that pass the lexical threshold.
This does not change Azure AI Search or register terms against particular pages.

## Evaluate the answer design first (no new Azure resources)

The core of v2 is three things: point-level quotations, quotes attached by the application, and per-claim verification. They can be tested without Azure AI Search or Container Apps, using local retrieval and an existing Azure OpenAI chat deployment (for example the one from v1):

```bash
pip install -e ".[local]"
export AZURE_OPENAI_ENDPOINT=https://<your-resource>.openai.azure.com/
export AZURE_OPENAI_CHAT_DEPLOYMENT=<your gpt-4.1-mini deployment>
export AZURE_OPENAI_API_KEY=<key>      # or omit and use `az login` with the Cognitive Services OpenAI User role
regrag eval
regrag eval --cases eval/exceptions.json   # v3: exception cases, with exception metrics
regrag acceptance --no-web                 # v3: the whole acceptance set, linking on and off, one summary
```

One run produces both sides of the comparison on the same retrieved fragments and the same generation. `summary.verification` reports claims generated and claims shown, rejections by rule and by the model, and whether the expected article was cited before and after verification. The Markdown report lists every shown and rejected claim and has a review column; the JSON preserves their full quotations. Review those quotations to determine whether verification removed wrong claims or lost correct ones. Reports also name the chat and verifier deployments, and a generation error still records what was retrieved.

The first pilot and its manual review are in [evidence/](evidence/eval-20261113T115349Z-review.md): the model verifier passed 21 of 21 shown claims, of which manual review found 4 partial and 2 wrong. The rules for legal force, exceptions and qualifiers were added afterwards and are checked against those 26 reviewed claims (`tests/test_pilot_review.py`). That shows they do what was intended there, not how they generalise; the next pilot should add new questions.

The full Azure stack below is for running the assistant as a service. The first evaluation does not need it.

**Reuse existing results before new calls.** The [retained run index](evidence/model-runs/README.md)
links the original reports, input hashes and available application commit. Run
`python -m pytest tests/test_saved_outputs.py` for offline regression replay; it makes
no model calls. Changed prompts/code still need a clearly labelled new measurement.
Historical replay is never presented as a fresh model score.

## Deploy to Azure

The [deployment and test manual](evidence/web-validation-manual.md) documents the commands, pass criteria and captured evidence for the local browser test and the Azure API smoke test.

Requirements: [Azure Developer CLI](https://aka.ms/azd) 1.24.3 or newer, Azure CLI, and Owner (or Contributor plus Role Based Access Control Administrator) rights on the subscription, because the template assigns roles. No local Docker is needed because the image is built in Azure Container Registry.

```bash
azd auth login && az login
azd env new regrag-dev
azd env set AZURE_LOCATION polandcentral
azd env set REGRAG_ALLOWED_IP_RANGES "203.0.113.10/32"   # optional: restrict the web app to your IP
azd env set AZURE_BUDGET_AMOUNT 50 && azd env set AZURE_BUDGET_EMAIL you@example.com   # optional
azd up
```

For the v3 test on Azure, follow the [Azure test runbook](docs/azure-v3-test-runbook.md); it ends with `regrag acceptance --azd-env`.

`azd up` provisions [infra/main.bicep](infra/main.bicep), builds and deploys the image, then runs the [postdeploy hook](scripts/postdeploy.sh), which points the ingest job at the new image and starts the first import. Until the import finishes, questions can fail with a search error.

**First-run waiting time:** for this fresh seven-source lab, allow roughly **10–15 minutes after the ingest job starts** before trying the first questions. This is an operational allowance based on the 25 November session, not a measured service guarantee; downloads, embedding, indexing and retries can take longer. The web page can already be visible while the search alias is not yet available. `azd deploy` starts import asynchronously and does not wait for it to finish. Prefer a successful ingest execution plus a cited smoke answer as the readiness signal. If it is still failing after that allowance, inspect execution status and logs rather than restarting deployment or launching duplicate imports.

Follow the import:

```bash
az containerapp job execution list -n "$(azd env get-value INGEST_JOB_NAME)" -g "$(azd env get-value AZURE_RESOURCE_GROUP)" -o table
```

Then open `azd env get-value WEB_URL`, or run the CLI against the deployment:

```bash
azd env get-values > .env.azure && set -a && . ./.env.azure && set +a
regrag ask "Under the AI Act, what transparency obligations apply to chatbots?"
regrag eval          # full ten-question pilot; writes JSON and a manual-review Markdown table to .local/eval/
```

Your user gets the same data-plane roles as the ingest job, so `regrag ingest --target azure` also works from a workstation.

**Region.** The default recommendation is `polandcentral` (Warsaw). Azure AI Search there supports the semantic ranker. The model deployments use `DataZoneStandard`, so prompts and answers are processed inside the EU data zone, while the corpus, index and logs stay in Poland. Microsoft's [AI Search region list](https://learn.microsoft.com/azure/search/search-region-support) (updated 23 October 2026) says Sweden Central is in high demand and blocks the creation of new search services. Model availability changes, so check before deploying: `az cognitiveservices model list --location polandcentral -o table`.

**Parameters** (`azd env set NAME value`): `AZURE_OPENAI_CHAT_MODEL` / `_VERSION` (default `gpt-4.1-mini` / `2025-04-14`), `AZURE_OPENAI_CHAT_SKU` / `AZURE_OPENAI_EMBEDDING_SKU` (default `DataZoneStandard`; `GlobalStandard` may process in any region and sometimes has more capacity), `AZURE_SEARCH_SKU` (`basic`; `free` disables the semantic ranker and allows one service per subscription), `REGRAG_ALLOWED_IP_RANGES`, `AZURE_BUDGET_AMOUNT`, `AZURE_BUDGET_EMAIL`.

**Cost.** Azure AI Search Basic bills a fixed hourly rate and is the main fixed cost. Container Apps scale to zero. OpenAI is billed per token: v1's ten-question pilot used about 31k tokens, and v2 adds one verification call per answered question. Embedding both acts costs a fraction of a cent and is skipped when the corpus has not changed. Check prices for your region in the [Azure pricing calculator](https://azure.microsoft.com/pricing/calculator/). **Remove everything with `azd down --purge`.**

### CI/CD

| Workflow | Trigger | What it does |
| --- | --- | --- |
| [CI](.github/workflows/ci.yml) | push to `main`, pull requests | ruff, pytest (offline fakes for Cellar, OpenAI and Search), `pip-audit` on the hash-pinned lock, Bicep build and lint, Docker build and smoke test (non-root user, `/healthz`, CSP header) |
| [Live ingest](.github/workflows/live-ingest.yml) | weekly, relevant pull requests | Real import from Cellar, [structure checks](scripts/check_corpus.py) on the real text (article coverage, point tables, AI Act Art. 5(1)(c) sub-points, no chapter headings in units), [exception-link checks](scripts/exception_report.py) (known rule/exception pairs, full link list, unresolved detections), retrieval-only pilot, exception and guidance cases (failing when an expected exception is not in the evidence), and the exception cases with linking off for comparison |
| [Deploy](.github/workflows/deploy.yml) | manual | `azd provision` and `azd deploy` with OpenID Connect federation, so no Azure secret is stored in GitHub |

For the deploy workflow, create an app registration with a federated credential for `repo:JeanneBM/regulatory-rag-assistant-v3:environment:azure`, grant it Owner on the subscription (or Contributor plus Role Based Access Control Administrator), and set the repository variables `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `AZURE_ENV_NAME` and `AZURE_LOCATION`.

## Security

- No secrets anywhere: OpenAI, Search, Storage and App Insights all have key auth disabled. The workloads use managed identities, and developers use `az login`.
- Separate identities: the web app can only read the index and the corpus, and only the ingest job can write.
- Questions and retrieved text are treated as untrusted. Prompts say so, outputs are schema-constrained, excerpt IDs are an enum, quotes are copied by the application, and the act filter is whitelisted before it enters an OData filter.
- The API validates input length, rate-limits per client (in memory, per replica), caps model-backed requests per day, returns generic 502s without provider details, and sends CSP, `nosniff`, `no-referrer` and `frame-ancestors 'none'` headers. The UI uses no third-party scripts. The OpenAPI UI is disabled.
- Telemetry records counts, scores, labels, tokens and latency. The question text is recorded only if `REGRAG_LOG_QUESTIONS=true`.
- Supply chain: hash-pinned runtime lock, `pip-audit` in CI, Actions pinned to commit SHAs, Dependabot for Actions, pip and the base image.
- The web endpoint is public unless `REGRAG_ALLOWED_IP_RANGES` is set. For other users, put Entra ID authentication (Container Apps authentication) in front of it.

## Configuration

All settings are environment variables, documented in [.env.example](.env.example) and [config.py](src/regrag/config.py). The most relevant: `REGRAG_BACKEND` (`local` | `azure`), `REGRAG_CLAIM_POLICY` (`strict` | `lenient`), `REGRAG_VERIFY_CLAIMS`, `REGRAG_CLAIM_REPAIR` (one rewrite of rejected exception claims, default on), `REGRAG_MIN_RERANKER_SCORE`, `REGRAG_TOP_K`, `REGRAG_MAX_LINKED_EXCEPTIONS` (v3; exception provisions added per question, default 4, 0 = off), `AZURE_OPENAI_VERIFIER_DEPLOYMENT` (to use a different model as the judge).

## Limitations

- The infrastructure default `gpt-4.1-mini` version `2025-04-14` is Deprecated;
  Microsoft lists retirement on **14 April 2027**. New access depends on whether
  the Azure subscription has previously deployed that model version. Choose an
  available supported model and set `AZURE_OPENAI_CHAT_MODEL`,
  `AZURE_OPENAI_CHAT_MODEL_VERSION` and the existing deployment name as applicable;
  a different model needs its own evaluation. See Microsoft's
  [retirement schedule](https://learn.microsoft.com/en-us/azure/foundry/openai/concepts/model-retirement-schedule)
  and [lifecycle policy](https://learn.microsoft.com/en-us/azure/foundry/openai/concepts/model-retirements).
- The [8 December operator inventory](evidence/azure-search-inventory-2026-12-08.md)
  returned no Azure AI Search services in the active subscription. It does not
  confirm deletion of the whole lab or zero total Azure spend. Other resource
  inventories and costs remain unverified; no further deletion was requested.
  Shared model resources are retained.
- The corpus is the original published acts, not consolidated versions. Amendments, corrigenda, delegated and implementing acts, annexes and recitals are not indexed. Retrieval timestamps are not dates of application.
- Retrieval thresholds are provisional, and the two development sets are small (18 answerable questions, 4 controls). Calibrate on 30–50 expert-reviewed questions, including adversarial ones, before relying on abstention behaviour.
- Claim verification is model-based and can be wrong in both directions. Keep the manual-review column in eval reports. The deterministic rules work on English quotations with English or Polish statements and catch only the patterns they name.
- Each claim is checked against its own quotation. v3 links, retrieves and reports exceptions in other units, but only those written in the detected forms with an explicit reference, plus declared PDF scope links. Not covered: "without prejudice to", "unless otherwise provided", "with the exception of", exceptions in annexes, recitals, delegated acts or other legislation, and act-wide scope rules such as AI Act Article 2. The GPAI Safety and Security chapter's SME reporting relief and other PDF scope statements are not linked.
- The citation-coverage check follows linked exceptions and counter-exceptions; it does not judge whether they apply to the question or whether their substance is stated correctly. An exception stated without citing its unit counts as missing. Every linked point must be cited, so broad lists such as DORA 16(1) can remain flagged under the bounded claim limit even if the answer addresses one relevant entity type. The panel retains the full source text for review.
- The first v3 GPT-4.1 run used local retrieval, not Azure AI Search: expected exceptions were cited in 5/8 cases and cited or shown in 6/8, with two length errors. Two subsequent focused runs had 4/4 expected citations and zero technical errors. The next two-case run had 2/2 expected citations: GEN01 gives the definition and X07 states the scope exception, but its source condition concerning a Member State decision is omitted despite the verifier's `supported` label. The subsequent deterministic guard catches that recorded omission; it recognises only the documented source/reference and decision forms and may reject other valid paraphrases. It is not a general semantic coverage check or an independent fidelity score. The first full run remains failed acceptance.
- Point units carry the text introducing their list, so a claim drawn from that introduction is cited as the point.
- Rate limits and daily caps are per replica.

## Repository layout

```
src/regrag/      cellar.py (download) · parser.py (citable units) · exceptions.py (v3: rule/exception links,
                 completeness check) · ingest.py · storage.py (local/Blob)
                 search_index.py (schema, versioned build, alias swap) · retrieval.py (Azure hybrid, local TF-IDF)
                 generation.py · verification.py · pipeline.py · api.py + static/ · evaluation.py
                 acceptance.py (v3 acceptance run) · cli.py
infra/           main.bicep + modules (openai, search, storage, registry, identities, rbac, apps, monitoring, budget)
eval/            pilot.json (ten pilot questions) · ai-guidance.json · exceptions.json (v3) · gate baseline
scripts/         azd postdeploy hooks, real-corpus structure and exception-link checks
tests/           offline tests with fakes for Cellar, Azure OpenAI and Azure AI Search
evidence/        validation reports (added after each run)
```

