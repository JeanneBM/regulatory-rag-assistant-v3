# Anonymized Azure acceptance outputs — 11 December 2026

These are derived copies of the 21 files from the original uploaded acceptance ZIP.
Full questions, generated statements, source quotations and official source links,
shown/rejected claims and verdicts, numeric metrics, usage and timings are preserved.
No model calls were made to create these copies.

## Removed infrastructure metadata

- Azure web, model, search and registry hosts use reserved `example.invalid` placeholders.
- The local user/project path is replaced with `<LOCAL_PROJECT>`.
- The lab resource group, ingest job and execution names use redacted placeholders.
- Formatting is normalized to UTF-8/LF. JSON objects and JSONL rows are reserialized.

The original private ZIP is unchanged. Its SHA-256 is
`5feb1b5fde11f55e739850ea47c17fd3d31bb99c418f12378edf65c988e47a3a`.
Original checksum values are retained as `original-checksums.json`; those hashes
apply to the original files, not these derived copies. Use `checksums.json` here
to verify the anonymized files. `anonymization-manifest.json` maps original relative
file names and hashes to derived names and hashes. No endpoint replacement map
containing the removed infrastructure values is published.

The scan found none of the original infrastructure suffix/host, user path, subscription
or principal identifiers in the resulting files. The original source documents are
public and their quotations/links are not anonymized.

## Result interpretation

26/26 required technical/citation criteria passed: 38 CLI cases plus web smoke,
zero technical errors, four control abstentions. Linking-on retrieved exceptions
8/8, cited them in 4/8 answers and cited or displayed them in 8/8. This does not
establish independently reviewed semantic fidelity. See the [result analysis](../../../v3-azure-acceptance-result-2026-12-11.md).
