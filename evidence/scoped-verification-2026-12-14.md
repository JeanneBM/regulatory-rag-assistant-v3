# Qualified duties and Code recitals

## X03 after PR #19

The three linked trials used clean commit `2e1cc00`, local TF-IDF retrieval,
the same corpus and question as the earlier regression, and GPT-4.1-mini
with strict model verification. The original source documents are pinned.
The optional audit was off. The archive checksums, plan, schedule, usage
records and result hashes were checked.

| Run | Repeat 1 | Repeat 2 | Repeat 3 | Repair batches |
| --- | ---: | ---: | ---: | ---: |
| [Earlier snapshot](final240-2026-12-14.md) | 4/5 | 5/5 | 5/5 | 1 |
| After PR #19 | 5/5 | 5/5 | 5/5 | 0 |

All three initial drafts included Article 6(2), the risk condition, points
(a)–(d) of 6(3) and the profiling override. The verifier supported all 18
statements. The run did not exercise the changed repair limit, so this
result cannot establish its effect. Six model calls used 13,853 tokens.
Citation coverage alone cannot establish legal correctness.

## P01 and E07 offline replay

The archive for the [240 earlier trials](final240-2026-12-14.md) contains
216 comparison trials and 24 regression trials. The replay reconstructed
draft statements from the recorded claims, merged parts and repair history.
It recomputed rule verdicts and group eligibility, then checked recorded
rejections against the new repair filter. It did not simulate new model
decisions or rerun the optional audit.

| Case | Recorded issue | New offline result |
| --- | --- | --- |
| P01 | The rule rejected three factors per draft because each lacked the effort qualifier. Three displayed answers contained only the general duty. | All nine drafts qualified for one intact source sentence in the original verification batch. |
| E07 | Four single-statement answers failed both actor and additions. The same statement with the same quote passed in four longer drafts. | All four rejections qualified for a single rewrite per page, followed by verification if the candidate is valid. |

No other case in the archive triggered either new selection path. All 370
previously displayed statements still passed the deterministic rules.
The E07 observation does not isolate a cause. The surrounding statements
and verifier inputs differed. Prompt edits can affect other questions too.

## Next model check

Run P01 and E07 three times each with linking enabled, strict verification
and audit disabled. For P01 inspect the best-effort qualifier, staff and
other persons, knowledge, experience, education and training, use context
and affected people. For E07 check attribution to the Code, lawful access
and the absence of an appropriate express reservation of rights. Distinguish
correct initial drafts from actual repairs. Check the original rejection and
fresh verdict when a repair was attempted. Keep refusals in the denominator.

The cohort remains exploratory. Human reference review is pending.
