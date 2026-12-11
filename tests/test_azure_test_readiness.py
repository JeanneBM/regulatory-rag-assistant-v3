"""Deployment-path checks that would otherwise only fail during a paid Azure test."""
import json
import os
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from regrag import acceptance, azure_acceptance, run_evidence

ROOT = Path(__file__).resolve().parents[1]


def clear_deployed_settings(monkeypatch):
    for key in list(os.environ):
        if acceptance._deployed_setting(key):
            monkeypatch.delenv(key)


def test_azd_build_args_are_name_value_items():
    # azd adds `--build-arg` itself and splits remote-build items at "=". A separate
    # "--build-arg" item fails remote builds with "environment variable is not set".
    docker = yaml.safe_load((ROOT / "azure.yaml").read_text(encoding="utf-8"))["services"]["web"]["docker"]
    assert docker["remoteBuild"] is True
    assert docker["buildArgs"] == ["REGRAG_APPLICATION_COMMIT=${REGRAG_APPLICATION_COMMIT}"]
    assert all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", item) for item in docker["buildArgs"])


def test_every_deployed_app_setting_is_an_azd_output():
    # --azure-live removes terminal settings that azd does not provide, so the CLI
    # can only mirror the web app if every app setting is also an azd output.
    bicep = (ROOT / "infra" / "main.bicep").read_text(encoding="utf-8")
    block = re.search(r"\n    settings: \{\n(.*?)\n    \}", bicep, re.S).group(1)
    settings = set(re.findall(r"^\s+([A-Z][A-Z0-9_]+):", block, re.M))
    outputs = set(re.findall(r"^output ([A-Z][A-Z0-9_]+) ", bicep, re.M))
    assert "AZURE_OPENAI_API_VERSION" in settings
    assert settings - acceptance.LOCAL_ONLY_KEYS <= outputs


def test_live_mode_drops_terminal_settings_the_deployed_app_does_not_use(monkeypatch):
    clear_deployed_settings(monkeypatch)
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "sentinel-secret")
    monkeypatch.setenv("REGRAG_TOP_K", "5")
    monkeypatch.setenv("REGRAG_LOCAL_DIR", "/tmp/my-cache")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://previous.example/")
    monkeypatch.setenv("PATH", os.environ.get("PATH", ""))
    logged = []
    values = 'AZURE_OPENAI_ENDPOINT="https://deployed.example/"\nREGRAG_BACKEND="azure"\n'
    monkeypatch.setenv("REGRAG_BACKEND", "local")
    acceptance.load_azd_env(lambda *a, **k: SimpleNamespace(stdout=values), prefer_azd=True, log=logged.append)
    assert "AZURE_OPENAI_API_KEY" not in os.environ and "REGRAG_TOP_K" not in os.environ
    assert os.environ["REGRAG_LOCAL_DIR"] == "/tmp/my-cache"
    assert os.environ["AZURE_OPENAI_ENDPOINT"] == "https://deployed.example/"
    assert "PATH" in os.environ
    assert logged == ["Ignoring terminal settings not used by the deployed app: AZURE_OPENAI_API_KEY, REGRAG_TOP_K"]
    assert "sentinel-secret" not in logged[0]


def test_local_mode_keeps_terminal_settings(monkeypatch):
    clear_deployed_settings(monkeypatch)
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "kept")
    monkeypatch.setenv("REGRAG_TOP_K", "5")
    monkeypatch.setenv("REGRAG_BACKEND", "local")  # restored after the test
    acceptance.load_azd_env(lambda *a, **k: SimpleNamespace(stdout='REGRAG_BACKEND="azure"\n'))
    assert os.environ["REGRAG_BACKEND"] == "local"
    assert os.environ["AZURE_OPENAI_API_KEY"] == "kept" and os.environ["REGRAG_TOP_K"] == "5"


def test_cli_tools_are_resolved_like_windows_cmd_wrappers(monkeypatch, tmp_path):
    # On Windows the Azure CLI is az.cmd, which subprocess cannot find as "az".
    paths = {"az": r"C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd",
             "azd": r"C:\Users\lab\AppData\Local\Programs\Azure Dev CLI\azd.exe"}
    monkeypatch.setattr(run_evidence.shutil, "which", lambda name: paths.get(name))
    clear_deployed_settings(monkeypatch)
    monkeypatch.setenv("AZURE_RESOURCE_GROUP", "rg-lab")
    monkeypatch.setenv("INGEST_JOB_NAME", "ingest-lab")
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        stdout = "" if command[1] == "env" else json.dumps(
            [{"name": "new", "properties": {"startTime": "2026-12-11", "status": "Succeeded"}}])
        return SimpleNamespace(stdout=stdout)
    acceptance.load_azd_env(run)
    azure_acceptance.wait_for_ingest(60, tmp_path, run=run, sleep=lambda _: None)
    assert [c[0] for c in commands] == [paths["azd"], paths["az"]]


def test_tool_lookup_falls_back_to_the_plain_name(monkeypatch):
    monkeypatch.setattr(run_evidence.shutil, "which", lambda name: None)
    assert run_evidence.executable("az") == "az"


@pytest.mark.parametrize(("name", "ignored"), [(".env.azure", True), (".env.local", True), (".env.example", False)])
def test_azd_exports_do_not_dirty_the_checkout(name, ignored):
    # README suggests `azd env get-values > .env.azure`; --azure-live refuses a dirty checkout.
    result = subprocess.run(["git", "check-ignore", "-q", "--no-index", name], cwd=ROOT, check=False)
    assert (result.returncode == 0) is ignored
