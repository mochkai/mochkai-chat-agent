"""The command-line chat loop and its settings handling."""

from collections.abc import Iterator
from typing import NoReturn

import pytest
from botocore.exceptions import NoCredentialsError
from langgraph.checkpoint.memory import InMemorySaver

from mochkai.cli import chat_loop, load_settings, parse_args, tracing_enabled
from mochkai.graph import build_graph
from mochkai.settings import DEFAULT_HAIKU_MODEL_ID, DEFAULT_SONNET_MODEL_ID
from tests.fakes import ScriptedChatModel


def scripted_input(lines: list[str]) -> Iterator[str]:
    yield from lines
    raise EOFError


def run_loop(model: ScriptedChatModel, lines: list[str]) -> list[str]:
    graph = build_graph(chat_model=model, system_prompt="test", checkpointer=InMemorySaver())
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
