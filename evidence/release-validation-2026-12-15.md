# v3 validation · 15 December 2026

[Aggregate counts](release-validation-2026-12-15.json) · [Earlier run](final240-2026-12-14.md) · [Focused retests](exception-handling-follow-up.md)

All 240 trials completed without technical errors on clean commit
[`602a3d0`](https://github.com/JeanneBM/regulatory-rag-assistant-v3/commit/602a3d0f4369cf5891b15f87c8209b2e40ea8877).
The run used local TF-IDF retrieval over 1,645 units, Azure OpenAI
GPT-4.1-mini (2025-04-14) for generation and verification, strict verification
and claim repair. The [deployed Azure acceptance test](v3-azure-acceptance-result-2026-12-11.md)
used an earlier build, a different corpus snapshot and Azure AI Search.

## Exception regression · 24 trials

Eight development questions ran three times each with linking enabled
and the optional audit disabled. The denominator includes every trial.

| Expected exception | 14 Dec | 15 Dec |
| --- | ---: | ---: |
| Reached the model | 24/24 | 24/24 |
| At least one required unit cited in the answer | 23/24 | 22/24 |
| All required units cited in the answer | 20/24 | 21/24 |
| All units cited or available in the source panel | 24/24 | 24/24 |

Seven questions had full citation coverage in all three repeats. X03
improved from 4/5, 5/5, 5/5 to 5/5 in every repeat. All three drafts
succeeded without a repair, so the trial cannot isolate the effect of
the new repair limit.

X07 accounts for all three incomplete results. The question asks about
DORA Article 6 and the benchmark tracks the eight units of Article 16(1).
The answer cited 0/8, 0/8 and 1/8 units, compared with 0/8, 1/8 and 1/8
in the earlier run. The same candidate statement with the same quotation
was rejected twice and accepted once. Both rejections questioned the wording
about exempted payment institutions. The saved panel data contained the
full provision in each repeat. A reader still needs to check whether the
answer covers the relevant conditions. Unit counts alone cannot decide this.

## Three configurations · 216 trials

Each configuration received 18 answerable questions and six controls,
each repeated three times. The expected source is the locator specified
before collection. This comparison uses v3 throughout.

| Configuration | Answers returned | Expected source cited | Controls declined | Withheld for review | Chat tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Linking off | 54/54 | 54/54 | 18/18 | 0 | 228,919 |
| Linking on | 54/54 | 53/54 | 18/18 | 0 | 269,819 |
| Linking and optional audit | 45/54 | 45/54 | 18/18 | 9 | 448,569 |

The single locator miss with linking was P05. The answer cited PDF pages
25 and 26 of NIST AI RMF 1.0. Page 25 lists the four functions and describes
the cross-cutting role of GOVERN. The rubric specifies PDF page 8. We retained
the miss under the frozen rule. A reviewer can consider alternate locators
for a future evaluation.

P01 retained the qualified duty and its factors in all nine trials across
the three configurations. E07 retained the signatories’ acknowledgement
and both conditions in all nine. The audit withheld E08 and E09 three times
each, P02 twice and E01 once. The nine decisions still need review before
estimating false blocks or recommending the audit.

## Evidence checks and limits

Both trial plans and the ordered search results matched the December 14 run.
Offline checks verified all 17 manifest entries, the schedules, result hashes,
usage records and quotations against the corpus. All 362 displayed statements
passed the deterministic checks. We recomputed the exception metrics and
checked every X07 panel against the eight original units. The 550 reported
model calls used 1,026,061 input and 62,667 output tokens.

The [five selected records](model-runs/2026-12-15/sample-answers.json) preserve
shown statements, source quotations, panel text and the recorded abstention.
The full raw archive and cloud environment details remain private.
The questions have been used in development. Human review of the references
and answers remains pending. These findings do
not establish legal accuracy or a statistically reliable advantage for a
particular configuration.
