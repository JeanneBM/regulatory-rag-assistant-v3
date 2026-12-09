# Local GPT-4.1 fidelity regression — 8 December 2026

**PoC milestone: implementation and automatic regression complete. Human
source-fidelity assessment was not performed.** These results do not establish
fully faithful answers, current legal applicability, compliance or production
readiness.

## Automatic results

The sixteen frozen questions were executed with local retrieval, Azure GPT-4.1
generation and verification, and the strict claim policy. After inspecting the
first results, the same questions were rerun following targeted corrections.
The follow-ups are regression on seen cases, not an untouched validation set or
an independently authored external benchmark.

| Check | First run | First follow-up | Final follow-up |
| --- | --- | --- | --- |
| Expected source retrieved | 9/12 | 12/12 | 12/12 |
| Expected source first | 4/12 | 7/12 | 7/12 |
| Expected source cited after verification | 8/12 | 11/12 | 12/12 |
| Control refusals matching the test expectation | 4/4 | 3/4 | 4/4 |
| Technical errors | 1 | 0 | 0 |

The final run, `fidelity-20261208T172103Z`, shows **25 claims** and rejects **one**.
No human fidelity scores are available for these 26 claim decisions or for
whole-answer completeness. The model verifier's labels are not treated as human
scores. The final run reports 78,481 tokens; earlier error-case usage was not
preserved, so summing the reports would not establish complete billing usage.

The corpus is the same retained 1,645-unit snapshot throughout:
`82665d30347a547ad31655f8fa4ca2d75f38461fd2341a6eb0f3a0d4fd27d1e6`.
The final run's clean local application commit was
`b157e7125722baed9074c1f3599aa6ffaecbaf7b`. The exact Windows case bytes hash is
`3d4bfbe3c3a246e99973b8ed119e560d84c2be7c8f6ab104229bc42064137922`;
normalising CRLF to LF matches the frozen question hash documented in the review
procedure. The retained final packet hash is
`b5e7fe93fe112bc519f237e82b17fccdc82f712d64839823bca3d421d3fccf17`.
The runner did not capture the resolved model version.

## Corrections included in this repository

- Local EU retrieval resolves a single explicit English/Polish article locator
  against source metadata, including paragraphs and lettered points. Matching
  units retain corpus order and `top_k`; a nonexistent locator yields no evidence.
  Ambiguous references retain lexical retrieval. PDF and Azure hybrid retrieval
  are unchanged.
- Generation states the existing 600-character limit and allows one regeneration
  from the same question and excerpts after an overlong statement. It does not
  truncate statements, relax the limit or bypass support verification. Successful
  attempts' usage is accumulated; another invalid reply remains an error.
- Verification recognises negated modal verbs as prohibitions and common Polish
  non-application wording as exceptions. This removes mechanical false positives;
  it does not automatically establish semantic support. Positive permissions
  replacing obligations and invented exceptions remain rejected.
- A conservative English/Polish scope rule refuses requests for consolidated
  legal text or independently verified current legal status before generation.
  The reason is preserved in the evaluation JSON. Normal original-wording
  questions and requests to consolidate research findings remain supported.
- `--follow-up-of` links a regression freeze to a completed earlier run and labels
  the reused cases accurately. Earlier outputs and ratings are not overwritten.

Offline verification: **231 tests and Ruff passed**; the web citation-link and
stale-evidence regression also passed. The existing development retrieval gate
retained every committed floor on the same corpus. Baseline thresholds were not
weakened to obtain the successful follow-up.

## Optional source-review form

The requested [self-contained HTML form](../docs/reviews/Regulatory_RAG_Human_Review_2026-12-08.html)
contains the final questions, shown/rejected statements, full quotations and
matching reference context. Download and open it locally; GitHub shows its source.
All manual ratings start blank. Model verifier verdicts are hidden. The form
records five source-support dimensions, answer completeness and refusal
justification, and exports review JSON tied to the report hash. It makes no
network requests for ratings; source links are opened only by the reader.

The English presentation includes translations of eight original Polish questions,
13 of the 26 shown/rejected model statements, and one refusal reason. These
display translations have not been independently validated. Original run text
remains embedded in the HTML, and recorded source quotations are unchanged; a
review of translated wording must not be reported as a review of the original
Polish model output.

The form is provided for a possible future review. **No human assessment is claimed
or currently assigned for this PoC milestone.**

## Practical limits

These are local TF-IDF/locator results using an existing Azure model; they do not
revalidate Azure AI Search, the hosted web app or infrastructure cleanup. Controls
still retrieve distractors (0/4 with empty retrieval): three refusals come from the
model, and one from the explicit corpus-version scope rule. They are not evidence
of a calibrated retrieval threshold.

The corpus contains original published acts and pinned guidance editions rather
than consolidated law. Keyword rules cover limited wording and languages. A model
verifier can accept an unsupported clause or reject a supported one; correct
individual statements can still leave an answer incomplete. Those limitations
remain open even though the automatic citation/refusal checks passed.
