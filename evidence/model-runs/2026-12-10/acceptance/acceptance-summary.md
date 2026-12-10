# v3 acceptance run 2026-12-10T10:05 UTC

Backend: local-tfidf; chat: readiness-phase3-gpt41; verifier: readiness-phase3-gpt41; linked exceptions per question: 4; corpus: fa20f46b851811a2345b6a487e82fccc3f5fb617e7255f783b4f7ba4662ff2d7.

| Criterion | Required | Result | Detail |
| --- | --- | --- | --- |
| Preflight: AI Act 53(2) linked to 53(1)(a), (b) | yes | pass | exception_to: ['AI_ACT-art-53-par-1-pt-a', 'AI_ACT-art-53-par-1-pt-b', 'GPAI_TRANSPARENCY-page-1-part-1', 'GPAI_TRANSPARENCY-page-2-part-1'] |
| Preflight: GPAI Transparency linked to AI Act 53(2) | yes | pass | exceptions: ['AI_ACT-art-53-par-2'] |
| Preflight: retrieval brings AI Act 53(2) for the 53(1) question | yes | pass | search 8, linked ['AI_ACT-art-53-par-2'] |
| No technical errors in any run | yes | FAIL | {'exceptions-linking-on': 2, 'exceptions-linking-off': 0, 'pilot': 0, 'guidance': 0} |
| Linking on: every expected exception reaches the model | yes | pass | 8/8 |
| Linking on: every expected exception is cited or shown to the reader | yes | FAIL | 6/8 (cited in the answer: 5/8) |
| Linking on: every answerable exception case has an answer citing its expected source | yes | FAIL | 6/8 |
| Comparison: linking off (v2 behaviour) on the same questions | no | info | retrieved 0/8, cited 0/8, cited or shown 8/8 |
| pilot: citations and abstentions no worse than v2 | no | pass | cited 8/8 (v2 8/8), abstained 2/2 (v2 2/2) |
| guidance: citations and abstentions no worse than v2 | no | FAIL | cited 9/10 (v2 10/10), abstained 2/2 (v2 2/2) |

| Run | Expected source cited | Abstentions | Exceptions retrieved | Cited | Cited or shown | Answers with unstated linked exceptions | Claims shown | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exceptions-linking-on | 6/8 | 0/0 | 8/8 | 5/8 | 6/8 | 1 | 15 | 23591 |
| exceptions-linking-off | 8/8 | 0/0 | 0/8 | 0/8 | 8/8 | 8 | 13 | 24324 |
| pilot | 8/8 | 2/2 | 2/2 | 1/2 | 2/2 | 3 | 27 | 43091 |
| guidance | 9/10 | 2/2 | 1/1 | 1/1 | 1/1 | 0 | 30 | 72600 |

Reports with every claim, its quotation and a manual-review column:

- exceptions-linking-on: eval-20261210T100644Z.json, eval-20261210T100644Z.md
- exceptions-linking-off: eval-20261210T100750Z.json, eval-20261210T100750Z.md
- pilot: eval-20261210T100944Z.json, eval-20261210T100944Z.md
- guidance: eval-20261210T101317Z.json, eval-20261210T101317Z.md

Model labels are not a fidelity review: fill in the manual column before quoting results.
