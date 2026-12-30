# AI Act: moving to the consolidated text of 27 July 2026

**Status: import and retrieval only. No model was called and nothing was deployed.**

## Why

Regulation (EU) 2026/1744 amended the AI Act with effect from 27 July 2026. Until now the
corpus held the original 2024 text (`32024R1689`), so answers could quote provisions that
have since been replaced. Article 4 on AI literacy is one of them. Annex III was missing too,
so X03, which asks which systems are high-risk under Article 6(2), could not be answered in full.

## What changed

- The import reads `02024R1689-20260727` from Cellar. It expects 119 articles and all eight
  Annex III entries, and stops on any other edition or structure.
- Retrieving Article 6(2) adds the full Annex III list. If an entry is missing, the assistant
  abstains. The web interface shows the list above the answer.
- An Azure index built from the old edition is rejected. **Rerun the ingest job before
  serving answers from a deployed version.**
- Questions about the consolidated AI Act are accepted. Questions about other dates, a
  consolidated DORA or what is in force today are still declined.

## Comparison with the original act

The live import check parses both editions and compares them unit by unit.

| Units, joined by label | Count |
| --- | ---: |
| Original act | 875 |
| Consolidated text, without Annex III | 970 |
| Identical in both | 821 |
| Different wording | 47 |
| Not found in the consolidation | 7 |
| New | 102 |

The seven are Article 4, now split into numbered paragraphs, and the six points of the
deleted Article 10(5). An AI assistant read the word-level differences behind the 47 changes.
They read as legislative edits, apart from Article 108(1), where only a footnote differs.
This is a check on the parser, not a legal review of the amendments. The check now fails if
any other article differs or any other provision disappears, or if amendment marks reach a quotation.

Cellar lists one consolidation of DORA, `02022R2554-20221227`, dated the day the act was
published. No later one was listed on 30 December 2026.

## Retrieval

Local TF-IDF on the new corpus, against the floors set on 1 December:

| Metric | Floor | New corpus |
| --- | ---: | ---: |
| recall@3 | 0.889 | 0.944 |
| recall@5 | 0.944 | 1.000 |
| recall@8 | 0.944 | 1.000 |
| MRR | 0.844 | 0.900 |
| Controls without evidence | 0.750 | 0.750 |

With linking on, all eight exception cases retrieved their expected exception. X03 also received
all eight Annex III entries. The floors were left unchanged. These are known development questions.

## Open

- No answers have been generated from the new text. Earlier model results do not carry over.
  The [prepared retest](../docs/ai-act-2026-retest.md) covers A01, A02, X03 and X07.
- The reference texts in `eval/optimality/cases.json` still quote the original act.
- Which provisions apply on a given date remains outside the assistant's scope.
