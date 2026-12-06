"""The command-line chat loop and its settings handling."""

import logging
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

import pytest
from botocore.exceptions import NoCredentialsError
from langgraph.checkpoint.memory import InMemorySaver

from mochkai.cli import chat_loop, load_faq, load_settings, main, parse_args, tracing_enabled
from mochkai.fallback import FaqRulesError, StaticKillSwitch, load_faq_rules
from mochkai.graph import ChatGraph, build_graph
from mochkai.settings import DEFAULT_HAIKU_MODEL_ID, DEFAULT_SONNET_MODEL_ID
from tests.fakes import ScriptedChatModel


def scripted_input(lines: list[str]) -> Iterator[str]:
    yield from lines
    raise EOFError


FIXTURES = Path(__file__).parent / "fixtures"


def run_loop(model: ScriptedChatModel, lines: list[str]) -> list[str]:
    graph = build_graph(chat_model=model, system_prompt="test", checkpointer=InMemorySaver())
    return run_graph(graph, lines)


def run_graph(graph: ChatGraph, lines: list[str]) -> list[str]:
    inputs = scripted_input(lines)
    output: list[str] = []
    chat_loop(graph, "c1", read=lambda _prompt: next(inputs), write=output.append)
    return output


def test_loop_prints_replies_until_quit() -> None:
    model = ScriptedChatModel(replies=["Hello there.", "Never printed."])
    output = run_loop(model, ["Hi", "/quit", "ignored"])
    assert "assistant> Hello there." in output
    assert len(model.calls) == 1


def test_loop_stops_at_end_of_input() -> None:
    model = ScriptedChatModel(replies=["One."])
    output = run_loop(model, ["Hi"])
    assert "assistant> One." in output


def test_new_command_starts_a_fresh_conversation() -> None:
    model = ScriptedChatModel(replies=["First.", "Second."])
    run_loop(model, ["Remember me", "/new", "Who am I?"])
    assert "Remember me" not in model.texts_sent(1)


def test_haiku_is_the_default_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MOCHKAI_MODEL", raising=False)
    assert load_settings(parse_args([])).chat_model_id == DEFAULT_HAIKU_MODEL_ID


def test_flag_switches_to_sonnet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MOCHKAI_MODEL", raising=False)
    assert load_settings(parse_args(["--model", "sonnet"])).chat_model_id == (
        DEFAULT_SONNET_MODEL_ID
    )


def test_env_var_switches_to_sonnet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOCHKAI_MODEL", "sonnet")
    assert load_settings(parse_args([])).chat_model_id == DEFAULT_SONNET_MODEL_ID


def test_tracing_follows_langsmith_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LANGCHAIN_TRACING_V2", raising=False)
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    assert tracing_enabled()
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    assert not tracing_enabled()


class FailingChatModel(ScriptedChatModel):
    def _generate(self, *args: object, **kwargs: object) -> NoReturn:
        raise NoCredentialsError()


def test_bedrock_errors_are_reported_and_the_loop_continues() -> None:
    graph = build_graph(
        chat_model=FailingChatModel(), system_prompt="test", checkpointer=InMemorySaver()
    )
    inputs = scripted_input(["Hi", "/quit"])
    output: list[str] = []
    chat_loop(graph, "c1", read=lambda _prompt: next(inputs), write=output.append)
    assert any(line.startswith("error: Bedrock call failed") for line in output)


def fallback_graph(model: ScriptedChatModel, *, kill_switch: bool = False) -> ChatGraph:
    return build_graph(
        chat_model=model,
        system_prompt="test",
        checkpointer=InMemorySaver(),
        faq_rules=load_faq_rules(FIXTURES / "faq" / "valid.yaml").rules,
        kill_switch=StaticKillSwitch(on=kill_switch),
        portfolio_url="https://portfolio.test",
        contact_url="https://portfolio.test/contact",
    )


def test_loop_shows_faq_answers_with_their_links() -> None:
    model = ScriptedChatModel()
    output = run_graph(fallback_graph(model), ["What's his tech stack?"])
    reply = next(line for line in output if line.startswith("assistant (fallback)> "))
    assert "He mostly works with Python, TypeScript and AWS." in reply
    assert "[GitHub](https://github.com/example)" in reply
    assert model.calls == []


def test_loop_shows_generic_answer_with_links_when_kill_switch_is_on() -> None:
    model = ScriptedChatModel()
    output = run_graph(fallback_graph(model, kill_switch=True), ["Has he led a team?"])
    reply = next(line for line in output if line.startswith("assistant (fallback)> "))
    assert "[Portfolio](https://portfolio.test)" in reply
    assert "[Contact page](https://portfolio.test/contact)" in reply
    assert model.calls == []


def test_kill_switch_flag() -> None:
    assert parse_args(["--kill-switch"]).kill_switch
    assert not parse_args([]).kill_switch


def test_missing_faq_file_means_no_rules(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="mochkai.cli"):
        assert load_faq(tmp_path) == ()
    assert "No FAQ rules file" in caplog.text


def test_malformed_faq_file_stops_the_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    knowledge_dir = tmp_path / "knowledge"
    shutil.copytree(FIXTURES / "knowledge", knowledge_dir)
    shutil.copy(FIXTURES / "faq" / "malformed" / "duplicate-id.yaml", knowledge_dir / "faq.yaml")
    monkeypatch.delenv("MOCHKAI_MODEL", raising=False)

    with pytest.raises(FaqRulesError):
        load_faq(knowledge_dir)
    assert main(["--knowledge-dir", str(knowledge_dir)]) == 1
    assert "duplicate rule id" in capsys.readouterr().err
