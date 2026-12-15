# Retained evaluation outputs

Keep paid model outputs here so regression work can reuse them without repeating
model calls. Preserve historical JSON, Markdown and companion commit files byte for
byte. Add a new run directory for changed code, model settings or corpus; do not
overwrite a prior run or silently turn replayed results into a fresh evaluation.

`2026-12-10/manifest.json` identifies the three original archives by SHA-256 and records
the size and checksum of each of their 18 files. `.gitattributes` disables newline
conversion in this directory so Windows/Linux checkouts preserve those hashes.
The raw archives are also retained with the uploaded user files; their extracted
reports here contain the reusable model outputs and quotations.

| Directory | Contents | Status |
| --- | --- | --- |
| [2026-12-15/sample-answers.json](2026-12-15/sample-answers.json) | Five [sample answers](../../SAMPLE_ANSWERS.md) with source quotations, a panel warning and an abstention | First linked repeat of selected cases from the [240-trial run](../release-validation-2026-12-15.md). Human review pending. |
| `2026-12-11/azure-acceptance-anonymized/` | Full anonymized reports, JSONL checkpoints, web response and metadata; original and derived checksums clearly separated | Same measured run; answer/source text and metrics preserved; infrastructure metadata anonymized |
| `2026-12-11/azure-acceptance-summary.json` | Derived metrics and original-file hashes for 38-case Azure hybrid run plus web smoke at commit `3fb3f66`; original ZIP retained separately | Technical/citation acceptance passed; exceptions retrieved 8/8, cited 4/8, cited or displayed 8/8; human fidelity review open |
| `2026-12-10/acceptance` | First 38-case GPT-4.1 run, four suites and acceptance summary | Failed full acceptance; two length errors |
| `2026-12-10/retest` | Two executions of X01/X03/X07/D03 plus application commit | Both have 4/4 expected citations, zero technical errors; X07 still states its exception only in the warning |
| `2026-12-10/completeness-134452` | X07/GEN01 run at commit `50f61f3`, original JSON/Markdown and commit companion | 2/2 expected citations, zero technical errors; X07 states the exception but a source condition is still omitted |
| `2026-12-10/offline-followup` | Retrieval measurements on the cached corpus, with/without definition priority | No model calls; development regression only |
| `2026-12-10/offline-scope-guard` | Replayed current rule decisions on the latest nine statements, linked to the unchanged source report | No model calls; the recorded X07 omission becomes `partial`, other decisions defer to the model |

The reports hold final shown/rejected claims, their quotations, labels, warnings,
retrieved IDs, model deployment names, corpus digest and reported usage. They are
not raw provider-response recordings: the failed drafts and original E-ID payloads
from the first run were not saved, and its failed-attempt usage is incomplete.

Offline reuse:

```bash
python -m pytest tests/test_saved_outputs.py
```

That test verifies original checksums, rechecks all 136 previously shown claims for
deterministic-rule regressions, and reconstructs an X07 stub from saved final
statements and quotes. The candidate exception text comes from the earlier D02
output. The reconstructed E IDs and small evidence set are test scaffolding, not
the original provider request or a newly measured answer to X07. Model verdicts are
not independent human fidelity labels.

At the earlier Member State checkpoint, one of the 136 saved statements became
`partial`. The later [offline closure](../v3-offline-closure-2026-12-11.md) also
rejects three captured sentence-qualification transfers, giving four deterministic
rejections among that historical set; the other 132 defer to semantic review.
Historical model labels and quotations remain unchanged. See
`python -m pytest tests/test_recorded_scope_condition.py` for kept/inverted/missing
condition cases and a check that a model `supported` label cannot override the rule.

For new paid runs, create a unique output directory and record its application
commit beside its reports. Retry changed cases first; retain full acceptance runs
separately. Never pool cases from different code versions into a new full-run score.

The separately retained 11 December archive and its independently checked checksums are described in
[Azure results](../v3-azure-acceptance-result-2026-12-11.md). It uses a different
backend, corpus digest and operator-configured model from the earlier local runs;
results are not pooled. All 20 manifest hashes match the original bytes.
