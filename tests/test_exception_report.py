"""The CI report script runs on a small corpus: it must report, not crash."""
import importlib.util
from pathlib import Path

from regrag.storage import LocalCorpusStore
from test_exceptions import article_53, eu

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "exception_report.py"


def load_script():
    spec = importlib.util.spec_from_file_location("exception_report", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_report_lists_links_and_fails_for_missing_required_pairs(tmp_path, monkeypatch, capsys):
    units = article_53() + [eu("DORA-art-15", 15, None, "a", act="DORA", ordinal=20),
                            eu("DORA-art-15-par-1", 15, "1", act="DORA", ordinal=21),
                            eu("DORA-art-16-par-1-pt-a", 16, "1", "a", act="DORA", ordinal=22, text=(
                                "1. Articles 5 to 15 of this Regulation shall not apply to:\n(a) small firms;"))]
    store = LocalCorpusStore(tmp_path)
    manifest = {"corpus_sha256": "f" * 64, "acts": {}}
    store.save_corpus(manifest, units)
    store.activate(manifest)
    monkeypatch.setenv("REGRAG_LOCAL_DIR", str(tmp_path))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    code = load_script().main()
    out = capsys.readouterr().out
    assert "AI_ACT 53(2) -> 53(1)(a), 53(1)(b)" in out.replace("%0A", "\n")
    assert "DORA 16(1)(a) -> 15(1), 15(a)" in out.replace("%0A", "\n")
    # Pairs required on the real corpus (54(6), 6(3), ...) are absent here.
    assert code == 1 and "::error title=exception links::AI_ACT 54(6)" in out
