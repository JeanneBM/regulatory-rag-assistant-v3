# v3 exception links on the real corpus — 9 December 2026

**Run:** GitHub Actions [Live ingest run 48355435081](https://github.com/JeanneBM/regulatory-rag-assistant-v3/actions/runs/48355435081),
commit `87631ad` on branch `v3-exceptions` (pull request #2); the same results were seen in the
earlier runs of that branch. The run's `corpus` artifact holds the corpus and every report. Real import from the EU Publications Office (Cellar),
NIST and the Commission's GPAI Code PDFs: 1,645 citable units, corpus digest `fa20f46b8518…`.
Retrieval only (local TF-IDF, top 8), **no model calls**: this shows what reaches the model, not
what the model writes.

## Linker on the real text

| Measure | Value |
| --- | --- |
| Exception phrases with an explicit reference detected | 28 |
| Units that are exceptions to other units | 26 |
| Units with at least one linked exception | 179 |
| Links | 921 |
| Detections that resolve to no unit | 0 |

Every link found, as printed by [scripts/exception_report.py](../scripts/exception_report.py)
(provision → provisions it modifies):

```
AI_ACT 6(3)(a)..(d) -> 6(2)                       By derogation from paragraph 2
AI_ACT 6(3) [text after the points] -> 6(3)(a)..(d)   Notwithstanding the first subparagraph (profiling)
AI_ACT 46(1) -> 43(1)..43(6)                      By way of derogation from Article 43
AI_ACT 53(2) -> 53(1)(a), 53(1)(b)                open-source exception
             + GPAI_TRANSPARENCY pages 1-6        declared scope link (page 4)
AI_ACT 54(6) -> 54(1)..54(5)                      The obligation set out in this Article shall not apply
AI_ACT 73(3), 73(4) -> 73(2)                      Notwithstanding paragraph 2 (shorter reporting deadlines)
AI_ACT 74(4) -> 79..83                            The procedures referred to in Articles 79 to 83 shall not apply
AI_ACT 74(7) -> 74(6)                             By way of derogation from paragraph 6
AI_ACT 86(2) -> 86(1)                             Paragraph 1 shall not apply
DORA 16(1)(a)..(h) -> Articles 5 to 15            Articles 5 to 15 of this Regulation shall not apply to:
DORA 30(3) [text after the points] -> 30(3)(e)    By way of derogation from point (e) (microenterprises)
DORA 31(8)(i)..(iv) -> 31(1)(a)                   The designation referred to in paragraph 1, point (a) shall not apply
```

The live-ingest job fails if any of these pairs disappears: AI Act 53(2), 54(6), 6(3)(a), 46(1),
86(2), DORA 16(1)(a), 31(8)(i), and the scope link from GPAI Transparency page 5 to AI Act 53(2).

The scope link rests on page 4 of the GPAI Code Transparency chapter, which says the chapter
covers the obligations of Article 53(1), points (a) and (b), "without prejudice to the exception
laid down in Article 53(2) AI Act". The import checks that sentence on the page and fails if it
is gone.

## Before and after on the same questions

`eval/exceptions.json` was run twice on the same corpus: with linking off
(`REGRAG_MAX_LINKED_EXCEPTIONS=0`, v2 behaviour) and on (default, 4).

| Case | Question about | Expected exception | Linking off | Linking on |
| --- | --- | --- | --- | --- |
| X01 | GPAI technical documentation | AI Act 53(2) | not retrieved | retrieved |
| X02 | Authorised representative, third-country GPAI providers | AI Act 54(6) | not retrieved | retrieved |
| X03 | High-risk systems under Article 6(2) | AI Act 6(3) | not retrieved | retrieved: points (a)–(d) and the profiling counter-exception |
| X04 | Conformity assessment under Article 43 | AI Act 46(1) | not retrieved | retrieved |
| X05 | Right to explanation, Article 86(1) | AI Act 86(2) | not retrieved | retrieved |
| X06 | Designation under DORA 31(1)(a) | DORA 31(8) | not retrieved | retrieved |
| X07 | DORA Article 6 ICT risk management framework | DORA 16(1) | not retrieved | retrieved |
| X08 | GPAI Code Measure 1.1 | AI Act 53(2) | not retrieved | retrieved |
| **Total** | | | **0/8** | **8/8** |

The same check in the other case files, with linking on: pilot A04 (AI Act 53, the v2 failure)
and D02 (DORA Article 6) retrieve 2/2; guidance case GPAI01 retrieves 1/1.

Linking appends units after the search results, so the expected source's rank is the same in
both runs (rank 1 in every X case) and the retrieval gate (`rag-gate`) passed unchanged.

## What this shows and what it does not

- It shows that, for these questions, the exception is now **in the evidence** the model receives,
  marked as an exception to the rule, and that the completeness check would have the exception
  to show if the answer leaves it out.
- It does not show that the model states the exception, how often the completeness check fires,
  or whether the added exceptions crowd out useful evidence. That needs a model-backed run:
  `regrag eval --cases eval/exceptions.json` with Azure OpenAI, plus manual review.
- The eight cases were written for this change by the same author, knowing the links. They are a
  regression set, not a held-out measurement.
- Linking also adds exceptions that may not matter for a question: DORA 16(1) is linked to every
  unit of Articles 5 to 15, so it appears for pilot D01 and D03 as well, and AI Act 53(2) appears
  whenever a GPAI Transparency page is among the search results.
- Exception forms outside the detected patterns ("without prejudice to", "unless otherwise
  provided", exceptions in annexes or other acts, act-wide scope rules such as AI Act Article 2)
  are not linked.
