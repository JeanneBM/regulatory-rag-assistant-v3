# Narrowing a GPAI Code recital answer

## Model run before this change

The December 15 diagnostic (Warsaw time) used clean commit `713c39f`, the
same six linked trial slots as the earlier local comparison, strict verification
and no optional audit. We verified the archive checksums, frozen questions,
schedule, recorded usage, retrieval IDs and source quotations. The 12 chat
calls used 35,714 tokens. Both tests used the same local TF-IDF corpus.

| Case | Earlier linked trials | PR #20 linked trials |
| --- | --- | --- |
| P01 | Two refusals and one general duty without the requested factors | Three supported answers containing the full qualified sentence |
| E07 | Two answers with both conditions and one refusal | Three answers with both conditions, each also including three extra statements |

All three P01 answers used the new joint verification path. None of the E07
answers exercised a rewrite. In all three E07 trials the main statement
omitted the recital's attribution to the signatories. Additional statements
cited pages on implementing commitments. One shortened the conditions for
other machine-readable protocols. These additions were unnecessary for the
question about recital (c)(iii). A supported label alone did not catch this.

## Offline check of this change

For a single explicitly identified nested recital, the candidate now joins
the acknowledgement introducing the list to the selected subpoint. It
preserves the original PDF page as evidence. The first model decision checks
whether the passage answers the question. The usual support verification
then checks the statement against that page. Rejection does not trigger a
free-form rewrite from other measures.

Using the recorded search results and the same corpus, the selector matched
all 12 E07 inputs across the earlier 240 trials and the six focused trials.
They yielded the same candidate from the Copyright Chapter on page 3.
It preserved the signatories' attribution, lawful access, and absence of an
appropriate express reservation by rightsholders. It contained no crawler or
protocol requirements. None of the other 234 inputs activated this path.

This replay checks selection and deterministic rules. The automated tests
use simulated model verdicts.

## E07 with the live model after PR #21

On December 15 we repeated the same E07 question three times on clean
commit `f4e6036`. Both runs used local TF-IDF retrieval, the linked variant,
strict verification and GPT-4.1-mini (2025-04-14) with the optional audit
disabled. The question, corpus, retrieved unit IDs and order matched across
all three pairs. We verified the archive checksums, trial schedule, source
quotations and usage totals.

| E07 measure | Before · `713c39f` | After · `f4e6036` |
| --- | ---: | ---: |
| Answers retaining both conditions | 3/3 | 3/3 |
| Main statements attributing the description to the signatories | 0/3 | 3/3 |
| Answers confined to the requested recital | 0/3 | 3/3 |
| Extra statements from pages 4–5 across the three answers | 9 | 0 |
| Model calls | 6 | 6 |
| Input + output tokens | 27,131 | 6,180 |

All three runs returned the same single statement. It combined the opening
of (c) with the full text of (iii) on page 3. The model accepted the passage
as relevant and the verifier marked it supported each time. No repair was
needed. The improvement was in attribution and scope. Both conditions were
already present before the change.

These are repetitions of one development question. The reference answers
still await human review. The token counts apply only to these runs.

## Limits

This is a narrow English extraction rule for a named GPAI Code chapter
and nested recital in a pinned edition. It requires a complete, unambiguous
list item with its governing acknowledgement in one retrieved unit. It
does not add recital links to the index. Other question forms and sources
continue to use ordinary generation, including questions about the crawler
measures themselves. The development cases do not constitute a holdout.
