# Azure test blockers fixed before the first live run — 11 December 2026

Base: merged PR #8, `4d6d880`. **No Azure deployment, model call or acceptance
score is recorded here.** These are fixes to the deployment and test path found by
reading the code against the tools it calls; the live run is still pending.

## Findings and fixes

| # | Problem | Effect on the planned test | Fix |
| --- | --- | --- | --- |
| 1 | `azure.yaml` listed `--build-arg` as its own `buildArgs` item. azd adds `--build-arg` itself; for remote ACR builds it splits each item at `=` and looks up an item without a value as an environment variable ([azd `dockerBuildArgsToAcrArguments`](https://github.com/Azure/azure-dev/blob/main/cli/azd/pkg/project/container_helper.go)). | azd 1.24.3+ (remote-build arguments forwarded since [#7997](https://github.com/Azure/azure-dev/pull/7997)): `azd up`/`azd deploy` and the GitHub deploy workflow stop with *resolving docker build arg "--build-arg" … environment variable is not set*. Older azd drops the arguments, the image reports no commit and `--azure-live` preflight fails. | One `NAME=VALUE` item. Runbook requires azd 1.24.3+. Test parses `azure.yaml`. |
| 2 | `--wait-ingest` ran `subprocess.run(["az", …])`. On Windows the Azure CLI is `az.cmd`, which `CreateProcess` does not find from the bare name. | `FileNotFoundError` on Windows (PowerShell or Git Bash) before any model call; the documented command could not run there. | Resolve `az` and `azd` with `shutil.which` (honours `PATHEXT`). |
| 3 | `--azure-live` replaced terminal settings that azd provides but kept others, e.g. `AZURE_OPENAI_API_KEY` from a local Path B run. The lab OpenAI resource has local auth disabled. | Every CLI model call, starting with the preflight query embedding, would fail with an authentication error. Stale `REGRAG_TOP_K` etc. would fail the settings comparison. | In live mode, application settings that azd does not provide are removed from the test process; names (never values) are printed. `REGRAG_LOCAL_DIR` is kept. `AZURE_OPENAI_API_VERSION` is now an azd output; a test checks that every app setting is an output. |
| 4 | README suggests `azd env get-values > .env.azure`, but only `.env` was ignored. | `--azure-live` refuses a dirty checkout. | `.env.*` ignored, `.env.example` still tracked; tested with `git check-ignore`. |
| 5 | A `Degraded` job execution was not treated as terminal. | The wait would run to its 30-minute timeout. | `Degraded` fails the wait immediately. |

## Offline validation

`python -m pytest`: **388 passed** (10 new); `ruff check src tests scripts`,
`node scripts/test-web-ui.cjs` and `git diff --check` passed.
Docker and Bicep were not available in this environment; the repository CI
`container` and `infra` jobs remain the check for the image and template.

The azd behaviour is taken from its source code, not from a live `azd up`. The
remaining semantic limits (DORA 16 guard scope, X07 DORA 6(4) transfer, absent
human fidelity ratings) are unchanged.
