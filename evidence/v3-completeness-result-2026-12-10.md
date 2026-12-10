# X07 / GEN01 model follow-up — 10 December 2026

**Both targeted behaviours improved, but full semantic fidelity is not established.**

Original archive: `v3-completeness-20261210T134452Z.zip`, SHA-256
`1b3501226e741973ffb0ae383df70e69b0ed2e2ba062dc49364b483c5013c4f6`.
Its three original files are preserved byte for byte in
[completeness-134452](model-runs/2026-12-10/completeness-134452/), alongside the previous
archives in the checksum manifest. No additional model call was made for this analysis.

The companion records application commit `50f61f37f080b9852670251b75462fc0f41f6a66`
(merged PR #5). The JSON report is timestamped 13:45:15 UTC. Backend: local TF-IDF;
generation and verification deployment: `readiness-phase3-gpt41`. Corpus:
`fa20f46b851811a2345b6a487e82fccc3f5fb617e7255f783b4f7ba4662ff2d7`.

## Recorded outcome

| Case | Expected source retrieved / ranked first / cited | Claims shown | Rejected | Technical errors |
| --- | --- | --- | --- | --- |
| X07 | yes / yes / yes | 5 | 0 | 0 |
| GEN01 | yes / yes / yes | 4 | 0 | 0 |

All nine shown claims were labelled `supported` by the model verifier. This is a
model judgment, not an independent human fidelity result. The two cases report
20,092 tokens in total. The run is a targeted development follow-up, not a new
38-case acceptance score; old results have not been pooled into a replacement score.

## What changed in X07

The answer now contains a claim citing DORA 16(1)(a), explaining the scope exception
to Articles 5 to 15 and the simplified ICT framework. Previously the exception was
only in the warning panel. `generation_stats` records one completion call, one
statement-length repair and two ordinary claims replaced to reserve space.

The report counts nine dropped claims overall. Only two are identified as budget
replacements; the saved counters do not locate the other seven between the initial
and supplementary outputs. The original discarded drafts were not recorded.

`exception_check` remains `incomplete`: point (a) is cited, and the full provision is
shown for uncited points (b)–(h). These points are simplified duties with a shared
scope lead-in, not seven more exempt entity types. The conservative full-fragment
metric therefore reports 0/1 fully cited but 1/1 cited or displayed. It must not be
read as saying the answer contains no exception at all.

### Remaining source-comparison concern — preliminary AI review

The source limits one category of institutions with the wording:

> in respect of which Member States have decided not to apply the option referred to in Article 2(4)

The generated statement instead says only:

> exempted institutions under Directive 2013/36/EU

That statement leaves out the Member State decision condition from the attached
quotation. On source comparison it appears incomplete, despite its `supported`
model label. This is flagged for human confirmation, not presented as an independent
legal opinion or as an expert-reviewed benchmark score. The full quotation remains
visible to the reader; citation and coverage checks do not prove semantic completeness.

## What changed in GEN01

The definition page (`NIST_GENAI-page-10-part-1`) is now ranked first and cited by
all four claims. The first claim directly defines confabulation as confident false
or erroneous GAI content, also covering divergence from prompts or contradiction
of previous statements. The other claims explain mechanisms and risks from that
same page. This resolves the observed relevance failure where the earlier answer
described mitigation actions without giving the requested definition.

## Next decision

Preserve and review these outputs before any further paid rerun. Technical execution,
retrieval and presence of the scope exception improved on the two known cases.
The remaining priority is human review of semantic qualifications, starting with
X07's omitted Member State condition. Neither a full acceptance pass nor production
readiness is claimed.
