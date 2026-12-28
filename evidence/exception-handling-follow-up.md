# Exception handling after the December 11 Azure test

[Project status](../README.md#status) · [Azure acceptance](v3-azure-acceptance-result-2026-12-11.md) · [240 local-retrieval trials](final240-2026-12-14.md)

## Reading the results

A claim can match a quotation while leaving out a condition elsewhere.
The [saved Azure answers](model-runs/2026-12-11/azure-acceptance-anonymized/exceptions-linking-on/eval-20261211T154420Z.md)
also include an example where a claim cited the wrong obligation. In X01,
the assistant treated an exemption concerning authorised representatives as
an exemption from preparing technical documentation. The model verifier
accepted it. A later rule rejects that recorded substitution.

| Change | Evidence | What remains uncertain |
| --- | --- | --- |
| Count repair slots by provision | [X03](scoped-verification-2026-12-14.md) cited 5/5 units in each of three trials. | All three drafts succeeded before repair. The new limit was exercised in simulation only. |
| Keep a qualified duty together with its factors | [P01](recital-scope-2026-12-15.md) used joint verification in all three trials. | One question cannot establish the effect on unrelated obligations. |
| Keep the introductory acknowledgement with a nested Code recital | [E07](recital-scope-2026-12-15.md) retained both conditions and attribution in all three trials, with no extra statements. | These trials used a known question and one source edition. |

The focused runs used local TF-IDF retrieval with Azure OpenAI. They do
not replace any outcomes in the earlier 240 trials. Human review of
the reference criteria and answer fidelity remains open.

## Verification and repair

The saved-output replay now blocks the captured scope, modality, joint-condition
and sentence-qualification errors. The verifier also performs one fresh check when
the statement retains a source condition verbatim or in close paraphrase.
The verifier still checks actor, modality, conditions, exceptions and additions.

[What was fixed, replay results and what remains unmeasured](v3-offline-closure-2026-12-11.md).
The December 11 Azure acceptance run predates these changes.

An answer-level follow-up now verifies an obligation together with exceptions stated
by sibling claims on the same source unit. Under strict model verification, a supported
joint statement replaces its parts. Otherwise their previous decisions are retained.
[Offline replay on the 216 recorded trial outcomes](answer-level-replay-2026-12-14.json)
identifies rule-passing merge candidates. It does not measure fresh model acceptance
or resolve the optional audit's false alarms.

### Bounded exception completion and repair

- **Missing citation.** A short draft can omit a linked exception too. One supplement
  may add up to two uncited provisions from the supplied excerpts. An invalid or
  overlong supplement leaves the original draft intact. Coverage warnings still apply.
- **Disputed omission.** For a verbatim source fragment reported as missing, an
  exact match or close English paraphrase can trigger one batched consistency check.
  The heuristic requires at least four distinct content words, 85% overlap and
  retention of polarity words. Overlap alone cannot approve a statement.
- **Rejected claim.** With model verification enabled, one call can rewrite eligible
  claims from up to three provisions in the draft. Points in one EU paragraph share
  a slot, so a fourth point can still be considered. Each keeps its own citation. The
  model receives the source text and the reason for rejection, including any
  joint verdict. Rewrites face the original rules and at most one batched model
  check. Only individually supported rewrites replace rejections. An unsuccessful
  repair leaves the prior decision in place. Set `REGRAG_CLAIM_REPAIR=false`
  to disable rewrites independently of supplementation and consistency checks.

The [December 14 offline replay](exception-checks-offline-2026-12-14.md)
covers the follow-up to PR #18. Two incorrect nested references are now blocked.
A disputed addition can use the same single recheck when the verifier explicitly
reports quoted wording as absent and both texts contain it. For a narrowly defined
English obligation and exclusion, the repair can send both source sentences
directly to verification. An actor error on a voluntary code exception can also
enter the bounded rewrite batch once per source unit.

For short English EU provisions, strict model verification can check a single
source sentence when the draft splits a best-effort duty from the factors it
must consider. Only a supported candidate can replace those claims. The report
keeps the original statements in `merged_from` and marks `merge_strategy` as
`qualified_sentence`. A Code exception rejected for both actor and additions
can now enter the same bounded rewrite as an actor error alone.
[Offline checks for P01 and E07 and the separate X03 model run](scoped-verification-2026-12-14.md)
document which paths were exercised.

For English questions about the conditions of an exception in a named,
nested GPAI Code recital, the assistant can extract a complete subpoint
together with its introductory acknowledgement. The model checks relevance
before the usual support check. The reader keeps the full page as evidence.
This requires an unambiguous, self-contained item on one page.
In [three live E07 trials with local retrieval](recital-scope-2026-12-15.md),
each answer kept both conditions and the signatories’ acknowledgement,
with no added statements from other pages. These trials repeated one question.

For English questions, clear summaries of the DORA Article 16(1) exemption
use the complete source sentence. Only a separate affirmative clause closely
matching the cited point can trigger a joint check with the source duty.
Negated or ambiguous duties retain the original wording for verification.
[Cause, offline replay and the open live test](x07-carve-out-2026-12-28.md).

Evaluation reports distinguish a citation to any part of an exception from
citations to all required units. For acceptance, each required unit must be
cited or shown with its source text. The [December 14 exploratory run](final240-2026-12-14.md)
used local retrieval and predates the change to count repair slots by provision.
The [X03 retest](scoped-verification-2026-12-14.md) cited all five required units
in each of three attempts. No draft needed repair, so the effect of the new
limit remains unmeasured.
