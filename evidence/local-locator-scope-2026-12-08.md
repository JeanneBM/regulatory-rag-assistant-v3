# Local locator and scope hardening — 8 December 2026

This follow-up fixes retrieval edge cases found after the earlier fidelity
regression. It is not a new model evaluation or human source-fidelity assessment.

## Changes

- Local EU lookup resolves `Article 3(1)` to a numbered definition point when
  the article has no numbered paragraphs. It does not reinterpret a missing
  paragraph in an article that has numbered paragraphs.
- The word `points` is recognised as a whole word. Explicit lists such as
  `Article 5(1), points (a) and (b)` restrict results to those points.
- Matching units are ranked by TF-IDF similarity before `top_k` truncation.
  Ties retain corpus order; an exact locator does not require the lexical
  minimum score. Nonexistent locators still return no evidence.
- The shared English/Polish version guard distinguishes current legal text from
  a current version of technical documentation. Requests for consolidated law
  remain out of scope. Azure AI Search query construction is unchanged.

## Offline validation

The parser-based regressions exercise numbered definition points, singular and
plural lettered points, a relevant tenth paragraph, and prevention of incorrect
numeric-point fallback. Scope regressions cover technical-document questions
and continued rejection of current legal-version requests.

All **244 tests**, Ruff and the web citation/stale-evidence regression pass.

The following checks also used the retained official-source corpus with 1,645
units and digest
`82665d30347a547ad31655f8fa4ca2d75f38461fd2341a6eb0f3a0d4fd27d1e6`:

| Check | Result |
| --- | --- |
| AI Act Article 3(1) | Returns the AI-system definition, point 1 of Article 3 |
| AI Act Article 5(1), points (a) and (b) | Returns both requested points |
| Article 26 question about informing affected persons | Paragraph 11 appears in the top eight instead of being excluded by document-order truncation |
| Existing development gate | All unchanged floors pass; recall@8 17/18, MRR 0.8444, clean retrieval controls 3/4 |
| Frozen fidelity cohort, retrieval only | Expected source retrieved 12/12; first 7/12; controls still retrieve distractors 4/4 |

There was no new source download, model call, Azure deployment or cleanup check
in this local validation. Previous citation/refusal results remain historical
results from their recorded run; they are not rerun results for this change.

## Remaining operational evidence

Azure lab deletion remains unconfirmed. Verify the actual lab subscription and
resource group before declaring cleanup complete. No resource was deleted by
this follow-up, and shared model resources must not be treated as disposable
lab resources.
