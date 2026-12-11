# Known-error closure — offline checkpoint, 11 December 2026

**Known output regressions are guarded offline. Real-model effectiveness of the
additional review is still unmeasured.** The operator requested offline work only;
no Azure resources or live model calls were used.

## What changed

| Observed problem | Change | What is actually verified |
| --- | --- | --- |
| Article 54(6) cited as a documentation exemption | A narrow source/reference guard rejects that substitution; generation/verifier prompts retain article scope, and new claims carry article titles as context | The recorded bad claim is stopped before model verification; the representative exemption and actual documentation claim still reach semantic review |
| An encouraged practice becomes a mandatory trailing clause | A same-action/object guard matches the encouraged practice, not a page-wide keyword | The recorded GPAI01 claim is rejected; unrelated commitments and explicitly encouraged wording are unaffected |
| One of two necessary conditions presented as sufficient | A conjunctive lead-in guard retains the joint-condition scope | Both recorded comparison-arm claims are rejected; an explicit one-of-two formulation still reaches semantic review |
| A qualifier is transferred between DORA 6(4)'s two sentences | A source-anchored guard rejects the captured mixed-scope wording; a claim solely about segregation uses its own governing sentence for exception checks | The recorded transferred qualifier is rejected; correct separate scopes and the segregation-only claim pass the deterministic stage |
| The verifier calls an explicitly retained condition missing | The output includes a verbatim source fragment. If that fragment is already present in the statement, one fresh review checks all five dimensions | Test doubles verify one bounded recheck, preserved usage and previous verdict, no automatic approval, no retry loop, and continued rejection on a second inconsistency |

The guards reject known failure patterns; they do not prove all valid paraphrases
are accepted or generalize to every actor, language, modality or legal condition.
Article titles provide context only, not evidence for a duty absent from a quotation.
The consistency recheck still uses a model and can be wrong. It may add one model
request per verification batch; provider retries remain governed by the existing SDK.

## Retained-output replay

[Machine-readable replay and source hashes](closure-2026-12-11/rule-replay.json):

- 10 December: **136** shown statements replayed; the existing Member State guard
  still rejects one captured omission, and the new sentence-scope guard rejects
  three captured qualifier transfers. The other 132 still defer to model review.
- 11 December CLI: **116** shown statements replayed; five now hit the reviewed
  new guards (one scope substitution, one modality strengthening, two conjunction
  omissions and one transferred qualifier). The other 111 still defer to model review.
- 11 December web: **5** shown statements replayed; no new rule rejection.

These are 257 previously seen statements, including repeated development outputs.
They are not 257 independent questions or a fresh accuracy benchmark. Absence of a
rule rejection means only that the rule did not find a problem, not that the claim
is semantically correct. Historical model labels, original outputs, anonymized
copies and their checksum manifests are unchanged.

## Additional development cases

[Eight new question formulations](../eval/closure-regression.json) cover
representative/documentation scope, joint conditions, voluntary practice, the Member
State qualification, sentence-specific scope, time-limited permission, intra-group
exclusion and voluntary framework status. Each has an AI-authored review rubric and
[frozen, hash-checked source excerpts](closure-2026-12-11/reference-excerpts.json)
traced to the retained reports.

This is a development regression set built with knowledge of the failures, not an
unseen held-out set or independent expert labelling. It has not been run against a
model, and no generated-answer score is claimed.

## Validation and completion boundary

442 pytest tests passed, including 21 new closure tests; Ruff, Node UI regressions
and diff whitespace checks passed. Tests include original/anonymized artifact
checksums, traceable case references, scoped positive/negative controls, grounded
recheck fragments, invalid/contradictory outputs, subset-ID remapping, failed-call
usage and preservation of earlier deterministic guards. Docker/Bicep checks remain
in CI.

**Offline implementation/regression work is complete at this checkpoint.** Live
measurement of omission detection, false rejections, answer availability and
remaining paraphrase/language coverage is explicitly deferred. Do not describe the
new code as having passed another Azure run or as guaranteeing complete answers.
