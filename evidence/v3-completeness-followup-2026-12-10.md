# Completeness follow-up and retained results — 10 December 2026

Base: merged PR #4, `737916f6bca8047894fe26a37c86c8711a8ef62d`.
Both original archives are now frozen under [model-runs](model-runs/README.md), with
15 byte-verified reports/companion files and checksums. No paid calls were made
while preparing this change.

## Model results already available

The focused archive contains two runs, at 10:57:52 and 11:21:29 UTC. Each has 4/4
expected sources cited, 21 shown claims, no rejections and zero technical errors.
Expected exceptions: 3/3 retrieved, 2/3 fully cited by the unit-coverage convention,
3/3 cited or displayed. X03's four formerly rejected statements and D03's
microenterprise qualification are unchanged text that now reached and passed the
model verifier. X01 now includes its open-source exception and systemic-risk limit.

These are known development cases, not a fresh 38-case acceptance pass or an
independent human assessment. The reports do not count repair attempts, so they
show absence of length failures but cannot prove which repair path executed.

## X07: reserve a bounded slot for the exception

Both saved X07 answers spend all six claims on ordinary Article 6 requirements.
They omit DORA 16(1) from the answer while its full text remains in the warning.

The generator now attempts one supplement when at least four ordinary claims have
used the ordinary-claim budget and a linked exception provision has no citation.
It can use only exception units already present in the model's evidence. It asks
for at most two short exception claims, groups duty fragments by provision, retains
existing exception claims and reserves space within the original total claim cap.
If the supplement returns no claims, the original answer and warning path remain.
All supplemented claims go through the normal source, length and support checks.

The answer still has at most two statement-length repair attempts shared across
both generation stages, and at most one exception-completion call. JSON reports
now include `generation_stats` (repair count, completion calls, replaced ordinary
claims), including on generation errors. This also makes future reuse diagnosable.

This targets saturated answers; it is not a semantic applicability decision and
does not force a supplement for every short answer that omits an exception. The
warning remains the fallback. DORA 16(1)'s eight duty fragments still use conservative
full-unit citation coverage, so explaining its scope in one claim can coexist with
an `incomplete` coverage warning for the remaining duty fragments.

## GEN01: prefer an explicit definition

For a literal definition question, local TF-IDF now gives priority to a source
sentence of the form “term refers to”, “term means” or “term is defined as”. The
term is extracted from the question. No word, document or page number is registered
for this fix. Source filters, lexical thresholds and explicit EU locators remain
enforced. Queries outside the recognised definition forms keep lexical ranking.
Azure AI Search is unchanged.

On the cached 1,645-unit official-source corpus, GEN01 moves from outside the top 8
to rank 1, retrieving the definition on NIST GenAI PDF page 10. On the existing
18-answerable/4-control development set, recall@8 becomes 18/18 and all current gate
floors pass. The before/after retrieval report is retained in
[offline-followup/retrieval.json](model-runs/2026-12-10/offline-followup/retrieval.json).
This is retrieval-only evidence, not proof that a model now answers the definition.

## Validation and next paid check

- 340 pytest tests passed; Ruff, Node UI regression and diff checks passed.
- Original report checksums pass, with no newline rewriting.
- All 127 saved shown claims still pass the deterministic-rule replay. This checks
  for new keyword-rule regressions, not truth or completeness.
- X07 reconstruction exercises the budget and source restrictions without live
  calls. Tests also cover unchanged exception claims, an empty supplement, invalid
  citations, normal rejection of an invented deadline and the shared repair cap.

Use `eval/completeness-retest-2026-12-10.json` for X07 and GEN01 first. Inspect that
X07 actually states the scope exception and that GEN01 explains the definition.
These two new live outputs are still pending. Keep the failed full run and both
prior focused runs as separate historical evidence.
