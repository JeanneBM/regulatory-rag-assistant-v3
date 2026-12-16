# Additional exception review

An optional review searches for exceptions that the linker may have missed. When
it identifies a missing qualification, cannot resolve the scope, or fails, the
app withholds the draft answer and shows that review is required. It does not
silently turn a warning into a complete answer or automatically rewrite legal text.

## What the reader sees

- **Omission found:** the answer is withheld; the finding appears with a quotation
  copied from an actually retrieved source and an official source link.
- **Uncertain or unavailable:** the answer is withheld; an incomplete review cannot
  release the draft or count as a successful control-question abstention.
- **No omission found in searched evidence:** the answer remains visible, with the
  explicit notice that other exceptions may exist. This is not a completeness guarantee.

Previously accepted draft claims remain in API/evaluation JSON as `withheld_claims`
for offline review. They are not rendered as the answer. The draft's old citation
coverage is retained separately as `withheld_exception_check`.

## How it works

1. A separate model request plans one to three searches from the question and
   verified draft. It receives no linker relations or list of known exceptions.
2. Searches call the retrieval backend directly. They preserve backend thresholds
   and source selection. A selected document limits the audit to that source;
   select All sources when cross-document evidence is needed.
3. Original source text and up to 16 new units form the review context. All text is
   screened by the prompt-injection guard. No source quotation is truncated to fit:
   exceeding the 80,000-character source budget, or quarantining evidence, withholds
   the draft rather than presenting a partial check as a successful review.
4. A separate prompt compares every accepted claim with the full supplied text,
   including conditions, applicability, exceptions and counter-exceptions. It must
   account for every claim exactly once. Findings must identify a supplied excerpt
   and contain a nonempty verbatim quotation from it. Invented IDs/quotes,
   contradictory verdicts, malformed output and provider/search failure cannot
   release the draft.

The extra review uses the verifier deployment, falling back to the chat deployment.
It is independent of the linker implementation, not independent human review and
not necessarily a different model. Correlated model errors remain possible.
Search can miss a provision and the reviewer can miss its meaning. This does not
establish coverage of the whole corpus or of legislation outside the imported set.

## Measured so far

Two exploratory local-retrieval runs on the 24-question cohort (three repeats,
strict verification) compared the audit variant with linking alone:

| Run | Answers returned (audit) | Withheld for review | Chat tokens, audit vs linking |
| --- | ---: | ---: | ---: |
| `55076a8`, 14 December | 38/54 | 9 | — |
| [`602a3d0`, 15 December](../evidence/release-validation-2026-12-15.md) | 45/54 | 9 | 448,569 vs 269,819 |

No withholding has been reviewed against the references, so false blocks cannot
yet be estimated. In the `55076a8` archive, the three E09 withholdings reported a
missing microenterprise exclusion that the withheld draft already stated. On
`602a3d0` the audit withheld E08 and E09 three times each, P02 twice and E01 once.
Until those decisions are reviewed, the audit stays a research option, not a
recommended default.

## Enable deliberately

The feature is **off by default** because it adds paid model/search work and, in
the exploratory runs so far, it withheld answers without a reviewed benefit
(see [Measured so far](#measured-so-far)). In an already configured terminal:

```bash
export REGRAG_EXCEPTION_AUDIT=true
```

Generation and strict model verification must also be enabled. Azure provisioning
accepts the same azd setting and exports it to both the app and CLI. Azure
acceptance checks that the two audit configurations match. If auditing is required,
the web smoke cannot pass with a missing audit result. Do not redeploy the deleted
lab just to inspect the saved previous outputs.

Each answered draft adds at most two application-level structured model requests
and three backend retrieval calls (some backends can issue multiple HTTP requests).
There is no application-level audit retry or repair loop; provider SDK retry policy
still applies. Completed model usage and review latency are recorded. Provider
failures can still omit usage, and embedding/search costs are not model chat totals.
Abstentions, retrieval-only responses and disabled mode make no audit requests.

## Validation status

Implemented and tested offline using queued model/search doubles, including an
unlinked synthetic scope exception with no linker trigger. The tests verify search
independence, grounding, bounded work, source filters, prompt-injection quarantine,
withheld drafts, output retention and UI behavior. They do **not** show that a real
model will find all exceptions or quantify improvement over the previous run.

The 11 December Azure results in README were measured before this feature. Their
original and anonymized reports are unchanged. A future model-backed evaluation
must be recorded separately and must report answer availability as well as omission
coverage, so blocking answers cannot masquerade as better answer quality.

Offline validation on 11 December 2026: **421 pytest tests passed** (33 new audit
cases), Ruff passed, Node UI regressions passed, and `git diff --check` passed.
Docker/Bicep checks are delegated to CI; no live Azure or model evaluation was run.

## Known-error follow-up

[Offline closure](../evidence/v3-offline-closure-2026-12-11.md) adds scoped output
guards and eight new development question formulations. Separately from this
audit's two-request budget, ordinary claim verification can make one consistency
recheck when a claimed missing source fragment is explicitly present in the
statement. It re-evaluates all five dimensions and never approves from overlap alone.
Actual post-change model quality remains unmeasured.
