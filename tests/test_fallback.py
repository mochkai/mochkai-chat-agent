"""Seam-1 tests for the router and Fallback Responder, plus FAQ rules loading."""

from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from mochkai.fallback import (
    FaqRule,
    FaqRulesError,
    StaticKillSwitch,
    is_fallback_reply,
    load_faq_rules,
)
from mochkai.graph import ChatGraph, ask, build_graph
from tests.fakes import ScriptedChatModel

FAQ_DIR = Path(__file__).parent / "fixtures" / "faq"
REPO_FAQ = Path(__file__).parent.parent / "knowledge" / "faq.yaml"
PORTFOLIO_URL = "https://portfolio.test"
CONTACT_URL = "https://portfolio.test/contact"


def fixture_rules() -> list[FaqRule]:
    return load_faq_rules(FAQ_DIR / "valid.yaml").rules


def make_graph(
    model: ScriptedChatModel, *, kill_switch: StaticKillSwitch | None = None
) -> ChatGraph:
    return build_graph(
        chat_model=model,
        system_prompt="You are a test Assistant.",
        checkpointer=InMemorySaver(),
        faq_rules=fixture_rules(),
        kill_switch=kill_switch,
        faq_max_words=12,
        portfolio_url=PORTFOLIO_URL,
        contact_url=CONTACT_URL,
    )


# --- Routing through the graph ----------------------------------------------------


def test_faq_match_answers_without_calling_the_llm() -> None:
    model = ScriptedChatModel(replies=["LLM answer."])
    graph = make_graph(model)

    reply = ask(graph, "c1", "What's his tech stack?")

    assert model.calls == []
    assert is_fallback_reply(reply)
    assert "He mostly works with Python, TypeScript and AWS." in reply.text
    assert "https://github.com/example" in reply.text
    assert reply.response_metadata["links"] == [
        {"label": "GitHub", "url": "https://github.com/example"}
    ]


@pytest.mark.parametrize(
    "message",
    [
        "STACK?",
        "what technologies does he use",
        "Where is he based?",
        "What\u2019s up",  # curly apostrophe
        "\uff33\uff54\uff41\uff43\uff4b",  # full-width letters, normalized by NFKC
    ],
)
def test_matching_ignores_case_punctuation_and_unicode_variants(message: str) -> None:
    model = ScriptedChatModel()
    reply = ask(make_graph(model), "c1", message)
    assert is_fallback_reply(reply)
    assert model.calls == []


@pytest.mark.parametrize(
    "message",
    [
        "Has he led a team?",
        "Tell me about his haystack project",  # "stack" only as part of a word
        "where is he",  # only part of the phrase "where is he based"
        "based where is he",  # phrase words out of order
    ],
)
def test_no_match_with_switch_off_reaches_the_assistant(message: str) -> None:
    model = ScriptedChatModel(replies=["LLM answer."])
    reply = ask(make_graph(model), "c1", message)
    assert reply.text == "LLM answer."
    assert not is_fallback_reply(reply)
    assert len(model.calls) == 1


def test_long_message_with_a_keyword_goes_to_the_assistant() -> None:
    model = ScriptedChatModel(replies=["LLM answer."])
    message = "How did he choose the stack for his last project and what trade-offs did he weigh?"
    reply = ask(make_graph(model), "c1", message)
    assert reply.text == "LLM answer."
    assert len(model.calls) == 1


def test_first_matching_rule_wins() -> None:
    model = ScriptedChatModel()
    # Matches both "tech-stack" (first in the file) and "location".
    reply = ask(make_graph(model), "c1", "stack and time zone?")
    assert reply.response_metadata["rule"] == "tech-stack"


def test_kill_switch_gives_generic_answer_with_portfolio_and_contact_links() -> None:
    model = ScriptedChatModel()
    graph = make_graph(model, kill_switch=StaticKillSwitch(on=True))

    reply = ask(graph, "c1", "Has he led a team?")

    assert model.calls == []
    assert is_fallback_reply(reply)
    assert "temporarily limited to basic answers" in reply.text
    assert PORTFOLIO_URL in reply.text
    assert CONTACT_URL in reply.text
    assert reply.response_metadata["links"] == [
        {"label": "Portfolio", "url": PORTFOLIO_URL},
        {"label": "Contact page", "url": CONTACT_URL},
    ]


def test_kill_switch_still_answers_matching_questions_from_their_rule() -> None:
    model = ScriptedChatModel()
    graph = make_graph(model, kill_switch=StaticKillSwitch(on=True))

    reply = ask(graph, "c1", "What's his stack?")

    assert model.calls == []
    assert "He mostly works with Python, TypeScript and AWS." in reply.text


def test_kill_switch_also_catches_long_questions() -> None:
    model = ScriptedChatModel()
    graph = make_graph(model, kill_switch=StaticKillSwitch(on=True))
    message = "How did he choose the stack for his last project and what trade-offs did he weigh?"

    reply = ask(graph, "c1", message)

    assert model.calls == []
    assert "temporarily limited to basic answers" in reply.text


def test_kill_switch_is_read_on_every_turn() -> None:
    model = ScriptedChatModel(replies=["LLM answer."])
    switch = StaticKillSwitch(on=False)
    graph = make_graph(model, kill_switch=switch)

    first = ask(graph, "c1", "Has he led a team?")
    switch.on = True
    second = ask(graph, "c1", "Has he led a team?")

    assert first.text == "LLM answer."
    assert is_fallback_reply(second)
    assert len(model.calls) == 1


def test_fallback_turns_are_part_of_the_conversation_history() -> None:
    model = ScriptedChatModel(replies=["LLM answer."])
    graph = make_graph(model)

    ask(graph, "c1", "What's his stack?")
    ask(graph, "c1", "Has he led a team?")

    sent = model.texts_sent(0)
    assert "What's his stack?" in sent
    assert any("He mostly works with Python" in text for text in sent)


def test_graph_without_rules_or_switch_always_reaches_the_assistant() -> None:
    model = ScriptedChatModel(replies=["LLM answer."])
    graph = build_graph(chat_model=model, system_prompt="test", checkpointer=InMemorySaver())
    assert ask(graph, "c1", "What's his stack?").text == "LLM answer."


# --- Loading and validating FAQ rules -------------------------------------------


def test_valid_file_loads_in_file_order() -> None:
    assert [rule.id for rule in fixture_rules()] == ["tech-stack", "location", "whats-up"]


def test_shipped_faq_file_is_valid() -> None:
    assert load_faq_rules(REPO_FAQ).rules


@pytest.mark.parametrize(
    ("file_name", "expected"),
    [
        ("duplicate-id.yaml", "duplicate rule id 'tech-stack'"),
        ("empty-match.yaml", "rule 'tech-stack' (rules[0]): match"),
        ("blank-phrase.yaml", "has no letters or digits"),
        ("missing-answer.yaml", "rule 'tech-stack' (rules[0]): answer"),
        ("unknown-key.yaml", "rule 'tech-stack' (rules[0]): regex"),
        ("bad-url.yaml", "rule 'tech-stack' (rules[0]): links.0.url"),
        ("bad-id.yaml", "rules[0]): id"),
        ("wrong-version.yaml", "version"),
        ("not-a-mapping.yaml", "must be a YAML mapping"),
        ("invalid-yaml.yaml", "not valid YAML"),
    ],
)
def test_malformed_file_fails_with_a_clear_error(file_name: str, expected: str) -> None:
    path = FAQ_DIR / "malformed" / file_name
    with pytest.raises(FaqRulesError) as error:
        load_faq_rules(path)
    message = str(error.value)
    assert expected in message
    assert file_name in message


def test_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_faq_rules(tmp_path / "faq.yaml")
