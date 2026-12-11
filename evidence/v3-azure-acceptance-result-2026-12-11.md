# Full Azure v3 acceptance — 11 December 2026

**Technical/citation acceptance passed. Semantic fidelity remains open.**

## Provenance

- Tested clean application commit: `3fb3f6654dc6adecdcd1d1fb246e0efe91eec29e`; CLI and deployed image matched.
- Backend: Azure AI Search hybrid, semantic ranker enabled, top_k 8, minimum reranker score 1.2; strict model verification; four linked exception provisions.
- Model deployments: `chat` for generation and verification, `embedding` for embeddings. Operator configuration in this session was GPT-4.1-mini 2025-04-14 DataZoneStandard and text-embedding-3-small. Raw runtime metadata records deployment names rather than independently attesting underlying provider model versions.
- Corpus SHA-256: `732c169b1a18592aa611827b3b4282d091a546387bff0d75eadca14139f86f87`.
- Run started 15:34:58 UTC, including ingest wait; final cohort report timestamp 15:49:17 UTC. Import succeeded at the deployment used by the run.
- Uploaded archive: `acceptance-20261211T153458499836Z.zip`, SHA-256 `5feb1b5fde11f55e739850ea47c17fd3d31bb99c418f12378edf65c988e47a3a`.
- The original uploaded ZIP is retained separately and unchanged. All 20 hashes in its supplied checksum manifest were independently checked and matched; ZIP CRC checks passed. The manifest itself is the twenty-first file. A [derived summary and all 21 file hashes](model-runs/2026-12-11/azure-acceptance-summary.json) are published here; raw cloud endpoints, identities, resource names and local paths are omitted. [Full anonymized outputs](model-runs/2026-12-11/azure-acceptance-anonymized/) now retain all answers, quotations and rejections. These are derived copies with separate hashes; original files remain unchanged.
- No new model calls were made to analyse this archive.

## Measured result

| Cohort | Cases | Expected source cited | Correct abstentions | Expected exception retrieved | Exception cited in answer | Exception cited or displayed |
| --- | --- | --- | --- | --- | --- | --- |
| Exceptions, linking on | 8 | 8/8 | n/a | 8/8 | 4/8 | 8/8 |
| Exceptions, linking off | 8 | 8/8 | n/a | 2/8 | 1/8 | 8/8 |
| Pilot | 10 | 8/8 | 2/2 | 2/2 | 1/2 | 2/2 |
| Guidance | 12 | 10/10 | 2/2 | 1/1 | 0/1 | 1/1 |

All cohorts were complete, with zero technical errors. The deployed web smoke also passed, returned an answered response and a complete exception-citation check. All required acceptance rows passed. See the [derived per-case and cohort summary](model-runs/2026-12-11/azure-acceptance-summary.json); the supplied original archive remains unchanged.

There are 34 answerable executions and four control abstentions among the 38 CLI cases. The CLI reports contain 116 shown and 20 rejected statements; the separate web answer has five shown statements. A shown statement's model label is not an independent fidelity judgment.

**PASS does not require the exception to be expressed in every generated answer.** It allows the full missing source text to be displayed for review. In linking-on, X03, X06, X07 and X08 still have incomplete exception citation checks; their source-text panels are why cited-or-displayed reaches 8/8. The linking-off arm still runs v3's warning mechanism and is an ablation, not an unchanged v2 system. Its Azure hybrid retrieval naturally found two expected exceptions. Do not reuse the older local 0/8 comparison as this run's result.

This is a seen development cohort. Different retrieval, corpus digests and model configuration prevent treating the earlier local GPT-4.1 run and this Azure GPT-4.1-mini run as a controlled before/after model-quality experiment.

## Targeted source comparison: remaining issues

The following are preliminary AI comparisons against the saved quotations, not independent human/expert ratings, a legal applicability assessment, or an exhaustive review of all statements. Claim indices are one-based within the specified case's shown or rejected claims.

1. **Exception in the warning instead of the answer.** Linking-on X07's DORA 16 scope statement was rejected by the narrow Member State rule. The generated wording says that Member States opted out without identifying the Article 2(4) option. The source remains in the warning. X08 and guidance GPAI01 also lose their generated exception statements, including numeric/provenance rejections for Measure 1.1 being absent from the specific quotation. These rejections must not simply be bypassed: cross-source references and semantic qualifications need proper evidence.
2. **X01 shown claim 6, AI Act 54(6): apparent scope/actor mismatch.** The claim describes an exemption from providers' technical-documentation preparation. Its cited unit exempts the obligation in Article 54, concerning authorised representatives. Article 53(2) separately governs documentation exemptions. The answer cites 53(2) elsewhere, but per-claim verification should not turn a 54(6) citation into support for a different obligation. This concern remains despite the supported model label.
3. **X03 apparent over-rejection.** Rejected claims citing Article 6(3)(a), (b) and (c) explicitly retain the significant-risk condition and decision-making qualification, but the model rejection notes say that condition is absent. This appears inconsistent with their saved text. Other fidelity defects, including exact scope or omitted details, still need review; no automatic relabelling is made here.
4. **Guidance GPAI01 shown claim 3: apparent strengthening of modality.** The generated statement puts following protocols and technical standards under mandatory wording. The cited Measure 1.3 makes quality/integrity controls a commitment but only encourages following the protocols and standards. The source comparison suggests a partial-support problem.
5. **Linking-off X03 shown claims 1 and 2: conjunction concern.** Each independently presents a condition from Article 6(1) as sufficient for high-risk classification, while the shared source lead-in requires both conditions. This is an observed issue in the comparison arm, not a finding about the linking-on final answer.

Independent review of actor, modality, conditions, exceptions and additions is still needed. The current metric is citation and warning coverage, not answer-level semantic completeness.

## Usage, cost and cleanup

Reported usage across four CLI cohorts: **216,123 tokens**. Web smoke: **9,360 tokens**. Combined: **225,483 tokens** (211,044 prompt; 14,439 completion). This excludes import/query embeddings, resource charges and any usage not returned in reports. Token totals cannot prove that the 20 PLN session budget was met. Actual final billing remains unverified.

The operator's cleanup transcript confirms successful `azd down --purge`, purged Log Analytics and Cognitive account, and the dedicated lab resource-group existence check returning `false`. This is operator-supplied cleanup evidence, not an independent post-cleanup API query from the reviewer.

Next work should reuse these saved outputs for source review and offline regression analysis. Another paid full run is not needed to preserve or inspect this result.
