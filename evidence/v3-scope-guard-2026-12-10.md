# Recorded X07 scope-condition guard — 10 December 2026

Base: merged PR #6, `27f21fb75e387794871fb196f9dd2937e67f4514`.
**No new model calls.** The original 18 retained files and their checksums remain
unchanged. The change is checked against saved outputs and controlled paraphrases.

## The known failure

At commit `50f61f3`, X07's DORA 16(1)(a) statement named institutions exempted under
Directive 2013/36/EU but omitted the source condition that Member States have
decided not to apply the Article 2(4) option. The model verifier still marked the
claim `supported`. The original output is retained as measured.

## Current rule behaviour

A deterministic guard applies only to DORA Article 16 when:

- The source contains the recorded explicit Member State decision condition.
- The statement explicitly references the Directive 2013/36/EU institution category.
- The statement lacks a recognised affirmative decision not to apply/exercise the
  option, with the original Member State actor and negative direction retained.

It returns `partial` with a condition-specific reason before model verification.
Under `strict` policy the incomplete claim is rejected; existing exception warnings
retain the source context. The guard does not generate a corrected statement.
Other entity categories sharing the lead-in are not forced to inherit this condition.

The recognised English/Polish forms are narrow. Valid alternative paraphrases may
be conservatively rejected; unrecognised references and other scope conditions may
remain undetected. A statement passing this guard still needs model/human review.
This is a post-hoc known-case regression, not a held-out quality measurement or a
general legal interpretation algorithm.

## Offline result

The [saved replay](model-runs/2026-12-10/offline-scope-guard/replay.json) links the
unchanged source report by SHA-256 and records the nine current rule decisions.
The recorded X07 omission changes from the historical model label `supported` to
current rule label `partial`. The other eight statements defer to semantic review;
they are not newly certified as supported.

Across all 136 previously shown statements, exactly that one classification changes.
The other 135 have no new deterministic rejection. This is not a 135/136 fidelity
score. A stub that labels every pending claim supported cannot override the rule's
partial verdict, so the latest nine-claim packet filters to eight accepted and one
rule rejection under that controlled offline test.

Validation: **353 pytest tests passed**, Ruff and Node UI regression passed. Tests
cover the original omitted condition, retained English/Polish wording, reversed
polarity, a negated decision, wrong actor/object, an unaffected entity category,
absence of the source condition and model-label precedence.

This result uses the already paid-for model output. A new paid run is not needed to
verify that this rule catches that stored claim. Whether future generated answers
retain all conditions remains a separate evaluation question.
