"""Seam-1 tests: the graph built through its factory, with a fake chat model."""

from langgraph.checkpoint.memory import InMemorySaver

from mochkai.graph import ChatGraph, ask, build_graph
from tests.fakes import ScriptedChatModel

SYSTEM_PROMPT = "You are a test Assistant."


def make_graph(model: ScriptedChatModel) -> ChatGraph:
    return build_graph(chat_model=model, system_prompt=SYSTEM_PROMPT, checkpointer=InMemorySaver())


def test_returns_the_model_reply() -> None:
    model = ScriptedChatModel(replies=["He has led a team of five."])
    graph = make_graph(model)

    reply = ask(graph, "conversation-1", "Has he led a team?")

    assert reply.text == "He has led a team of five."


def test_model_receives_system_prompt_and_visitor_message() -> None:
    model = ScriptedChatModel()
    graph = make_graph(model)

    ask(graph, "conversation-1", "Has he led a team?")

    sent = model.texts_sent(0)
    assert sent[0] == SYSTEM_PROMPT
    assert sent[-1] == "Has he led a team?"


def test_follow_up_in_same_conversation_sees_earlier_turns() -> None:
    model = ScriptedChatModel(replies=["He worked at Acme.", "Then he joined Globex."])
    graph = make_graph(model)

    ask(graph, "conversation-1", "Where did he work first?")
    ask(graph, "conversation-1", "And after that?")

    follow_up = model.texts_sent(1)
    assert "Where did he work first?" in follow_up
    assert "He worked at Acme." in follow_up
    assert follow_up[-1] == "And after that?"


def test_other_conversation_does_not_see_earlier_turns() -> None:
    model = ScriptedChatModel(replies=["He worked at Acme.", "I don't know yet."])
    graph = make_graph(model)

    ask(graph, "conversation-1", "Where did he work first?")
    ask(graph, "conversation-2", "And after that?")

    other = model.texts_sent(1)
    assert "Where did he work first?" not in other
    assert "He worked at Acme." not in other
    assert other == [SYSTEM_PROMPT, "And after that?"]
