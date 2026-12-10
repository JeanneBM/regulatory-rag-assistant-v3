# Exception citation coverage regressions — 10 December 2026

Base reviewed: `6c0ebc1fc000c1593db32b0a5864b1e0c5d7995e`.
These are offline code and source-text checks. No Azure resources were created and
no model calls were made; this is not a measurement of model answer fidelity.

## Reproduced failures and changes

| Trigger | Before | After |
| --- | --- | --- |
| Answer cites AI Act 6(2) and omits the 6(3) derogation | Warning contains points (a)–(d), omitting the profiling counter-exception | Follow exception links recursively; warning includes the profiling text, even when it was outside generation evidence |
| Answer cites DORA 6(1) and only the excluded entity in 16(1)(a) | `exception_check.status=complete`; other seven points disappear from the warning | `incomplete`, with the seven `uncited_unit_ids` and the full provision text |
| Eight answerable exception cases; one cited answer and seven abstentions | Exception coverage is 1/1; required acceptance checks can pass | Coverage is 1/8; acceptance also requires an answer citing the expected source for every answerable exception case |
| All linked units have citations | UI says the exceptions are stated in the answer | UI describes citation coverage and asks the reader to review completeness and applicability |

`complete` remains an API status for citation coverage only. It does not establish
that the claims state every condition, or that each linked exception applies to the
question. All linked units must be cited; broad lists can remain flagged under the
bounded claim limit. Partial warnings retain full source context. Failed source
lookups remain warnings and do not count as displaying the exception in evaluation.

## Validation

Eight new Python regressions failed against the reviewed implementation and pass
with the fix. A ninth guards the expected denominator when retrieval itself fails.
They cover counter-exceptions with linking limits 0, 1 and 4, missing
lookups and cycles, partially cited lists, mixed citations/displayed text, explicit
expected-unit lists, abstention denominators and rejection of legacy partial ratios.

```bash
python -m pytest                    # 319 passed
node scripts/test-web-ui.cjs        # passed, including citation-coverage wording
ruff check src tests scripts       # all checks passed
```

Pytest emitted one dependency deprecation warning from the AnyIO plugin.

Additional checks reused the saved 1,645-unit official-source corpus fetched on
1 December 2026 (`2026-12-01T18:32:38.342003+00:00`), not a new import. Recomputed
v3 links match the recorded counts: 28 detections, 26 exception units, 179 rule
units, 921 links and zero unresolved detections.

- AI Act 6(3)'s profiling text appears in the warning when only 6(2) is cited,
  for retrieval linking limits 0, 1 and 4.
- Citing only DORA 16(1)(a) leaves (b)–(h) listed as uncited.
- Expected exception retrieval on the eight development cases remains 0/8 with
  linking off and 8/8 with linking on.

The next model-backed acceptance run must still be followed by manual fidelity
review. Existing model-backed evidence in this repository is from v2.
