# Paid retest on the July 2026 AI Act

Four known questions, three repeats, 12 answers. It asks whether the model handles the new
text and the DORA Article 16(1) fix. It does not measure general accuracy.

| Case | What is new |
| --- | --- |
| A01 | Article 4 on AI literacy was replaced |
| A02 | Article 5 gained new prohibitions around the social scoring point |
| X03 | The model now receives all eight Annex III entries |
| X07 | The DORA 16(1) exemption is quoted in full. No live result yet |

## 1. Free check

Needs no Azure access. It downloads the corpus when required and makes no model call.

```
git switch main
git pull
git status --short
pip install -e ".[local]"
regrag retest
```

Continue only when `git status --short` prints nothing and the report says `"ready": true`.
If the pull request is not merged yet, use its branch instead of `main`.

## 2. Connect the model

PowerShell:

```powershell
$env:AZURE_OPENAI_ENDPOINT = "https://<your-resource>.openai.azure.com/"
$env:AZURE_OPENAI_CHAT_DEPLOYMENT = "<your gpt-4.1-mini deployment>"
az login
```

Bash:

```bash
export AZURE_OPENAI_ENDPOINT="https://<your-resource>.openai.azure.com/"
export AZURE_OPENAI_CHAT_DEPLOYMENT="<your gpt-4.1-mini deployment>"
az login
```

The signed-in account needs the Cognitive Services OpenAI User role. No Azure AI Search or
Container Apps are needed: retrieval is local. Use `gpt-4.1-mini` to stay comparable with the
December runs. Run `regrag retest` once more; it should print no warnings.

## 3. Paid run

```
regrag retest --execute --max-pln 2
```

The defaults assume USD 0.44 per million input tokens, USD 1.76 per million output tokens,
4.0 PLN per USD and 23% tax. **Check them against your deployment's price** and override them
with `--input-usd`, `--output-usd`, `--usd-pln` and `--tax`.

At these rates the 240 December trials come to about PLN 2.80 in total. Twelve answers should
cost well under PLN 1, although X03 now sends a longer prompt. Before each request the worst
case is reserved, and the run stops rather than exceed the limit. This is an estimate, not an
Azure billing cap.

The run refuses to start with uncommitted changes, an old corpus or missing evidence. SDK
retries are off. If a call fails or its usage is unknown, the run stops and keeps what it has.

## 4. Review

Results are saved in `.local/retest-<time>/` and as a ZIP. Fill in `review.md`: it lists each
answer, its quotations and the checks, which were written before the run.

- **Pass:** every check passes in all three repeats.
- **Unstable:** a check fails in one or two repeats. Report the count.
- **Fail:** a check fails in all three, or the run is incomplete.

Do not change prompts and rerun until it passes. Keep every run, including failed ones. The
provider's reported model name is in `report.json`; also note the model version shown in Azure.
