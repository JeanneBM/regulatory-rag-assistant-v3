# Exception checks after PR #18 — offline replay

This replay used existing outputs only. It sent no requests to a model.
The two comparison runs used the same 216 scheduled trials and corpus.
The 12 additional trials ran only on c90e01d with linking enabled.
The reference review is pending.

| Captured output | Trials | Shown claims | Rejected by the updated rules |
| --- | ---: | ---: | ---: |
| 55076a8 comparison | 216 | 236 | 0 |
| c90e01d comparison | 216 | 265 | 0 |
| c90e01d regression | 12 | 60 | 2 |

The replay verified archive checksums, frozen schedules and result digests.
It matched each shown quote to the local corpus unit and applied the updated
rules to all 561 shown claims. A claim can contain multiple sentences.
Passing the rules establishes eligibility for semantic review only.

## Findings

- **X08.** REG-X08-1 and REG-X08-3 nested paragraph 1 inside paragraph 2.
  Both now fail before model verification. The checker recognizes common
  English and Polish paragraph forms and a narrow reference to a pair of
  lettered points. It does not resolve every range, cross-act or point reference.
- **X03.** The rejected claim in REG-X03-1 and the source both contain the
  wording that the verifier reported as absent. Replaying the saved note and
  failed checks selects this claim for one consistency recheck. The new
  verdict is unknown.
- **X07.** The three answers cited 0, 1 and 0 of 8 expected units. The UI
  reports a partial count and preserves the full warning. In all 12 historical
  trials, 10 answers cited at least one expected exception unit and 8 cited
  all required units. These figures describe the recorded answers before
  filtering X08. They say nothing about whether every point was material.
- **E01.** Seven rejected claims qualify for a single joint review of the
  two source sentences. Each individual sentence fits the 600-character
  limit. The complete pair passes the rules in all seven cases. The original
  logs do not establish why each earlier rewrite produced no candidate.
- **E07.** All nine actor-related rejections at the trial level now yield
  one rewrite target per trial. The prompt asks for explicit attribution
  to the voluntary code or its signatories. A new model verdict is required.

For replay, reconstruct evidence from both retrieved IDs and added linked
exception IDs. Ignore null repair metadata inserted by the evaluation
serializer when selecting targets. Keep the saved verdicts and the original
review packets unchanged. The added regression tests use local fixtures and
simulated model responses. Run them with
`python -m pytest tests/test_offline_exception_checks.py tests/test_evaluation.py`.

## Recorded result digests

These are the SHA-256 digests of the canonical result arrays in each
completion receipt, in the same order as the table. Raw trial archives and
deployment metadata are excluded.

- `74b0d44bbe56e1f705b767d90c03651085c099f1298817ad0bb7c7e54a60d7b5`
- `499090ff75763804d256d2f57b2d76465e2c64c11b36753d41b22c43801e5b14`
- `011872b6c8b796750a8bef76a2d6a8cd08bded4d0f7e85d782e0e50a15fa3746`
