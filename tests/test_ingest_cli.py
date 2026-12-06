"""The ``mochkai-ingest`` command runs locally against the in-memory store."""

from pathlib import Path

import pytest

from mochkai.knowledge.cli import main

FIXTURE_KB = Path(__file__).parent / "fixtures" / "kb-ingest"


def test_dry_run_with_fake_embedder_reports_what_it_would_store(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main(["--kb", str(FIXTURE_KB), "--embedder", "fake", "--show-chunks"])

    out = capsys.readouterr().out
    assert exit_code == 0
    assert "work-history/acme-corp.md [work_history]: 4 chunk(s)" in out
    assert "work-history/acme-corp.md#2" in out
    assert "Highlights > Checkout rewrite" in out
    assert "10 record(s) from 4 source(s)" in out
    assert "nothing was persisted" in out


def test_invalid_knowledge_base_exits_1_naming_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "projects").mkdir()
    (tmp_path / "projects" / "broken.md").write_text("no front matter\n")

    exit_code = main(["--kb", str(tmp_path)])

    assert exit_code == 1
    assert "projects/broken.md: missing front matter" in capsys.readouterr().err


def test_rejects_a_tiny_token_budget(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--kb", str(FIXTURE_KB), "--max-tokens", "10"])

    assert excinfo.value.code == 2
    assert "--max-tokens" in capsys.readouterr().err
