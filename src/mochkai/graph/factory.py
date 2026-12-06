"""The graph factory: assembles the Assistant's LangGraph graph from its dependencies.

Every external dependency is passed in as a keyword argument, so tests can swap
in fakes (the graph seam) and production code can pass real Bedrock and DynamoDB
clients. New dependencies (FAQ rules and the kill-switch reader in milestone 3,
the embedder and VectorStore later) are keyword-only arguments with defaults, so
existing callers keep working.

The graph is ``START -> router -> (fallback_responder | assistant) -> END``. The
``router`` is deterministic (no LLM): it picks ``fallback_responder`` when the kill
switch is on or a short message matches an FAQ rule, and ``assistant`` otherwise.
"""

from collections.abc import Sequence
from typing import Final, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver

# langgraph ships without a py.typed marker and some of its generics resolve to
# Unknown under strict pyright, so its calls are confined to this module and the
# few unavoidable diagnostics are silenced line by line.
from langgraph.graph import END, START, MessagesState, StateGraph  # pyright: ignore[reportMissingTypeStubs]
from langgraph.graph.state import CompiledStateGraph  # pyright: ignore[reportMissingTypeStubs]

from mochkai.fallback import (
    DEFAULT_CONTACT_URL,
    DEFAULT_FAQ_MAX_WORDS,
    DEFAULT_PORTFOLIO_URL,
    FaqRule,
    KillSwitch,
    StaticKillSwitch,
    generic_answer,
    match_rule,
    rule_answer,
)

ROUTER_NODE: Final = "router"
FALLBACK_NODE: Final = "fallback_responder"
ASSISTANT_NODE: Final = "assistant"

type Route = Literal["fallback_responder", "assistant"]


class ChatState(MessagesState):
    """Graph state: the conversation's message history.

    Retrieved sources join the state with the ``search_knowledge`` tool in
    milestone 2.
    """


type ChatGraph = CompiledStateGraph[ChatState, None, ChatState, ChatState]
"""The compiled Assistant graph."""


def build_graph(
    *,
    chat_model: BaseChatModel,
    system_prompt: str,
    checkpointer: BaseCheckpointSaver[str] | None = None,
    faq_rules: Sequence[FaqRule] = (),
    kill_switch: KillSwitch | None = None,
    faq_max_words: int = DEFAULT_FAQ_MAX_WORDS,
    portfolio_url: str = DEFAULT_PORTFOLIO_URL,
    contact_url: str = DEFAULT_CONTACT_URL,
) -> ChatGraph:
    """Build and compile the Assistant graph.

    Args:
        chat_model: The LLM the ``assistant`` node calls (Bedrock in production,
            a scripted fake in tests).
        system_prompt: The system prompt, normally from ``build_system_prompt``.
        checkpointer: Conversation memory. One thread per conversation id; pass
            ``None`` for a stateless graph.
        faq_rules: FAQ rules for the Fallback Responder, in file order. Empty by
            default, so only the kill switch can route to it.
        kill_switch: Read once per turn; while on, every turn goes to the Fallback
            Responder. Defaults to a switch that is always off.
        faq_max_words: Messages longer than this many words are never matched
            against FAQ rules.
        portfolio_url: Portfolio link in the generic kill-switch answer.
        contact_url: Contact page link in the generic kill-switch answer.

    Returns:
        The compiled graph. Invoke it with ``{"messages": [...]}`` and a config of
        ``{"configurable": {"thread_id": conversation_id}}``.
    """
    system_message = SystemMessage(content=system_prompt)
    switch: KillSwitch = kill_switch if kill_switch is not None else StaticKillSwitch()
    rules = tuple(faq_rules)

    def latest_visitor_text(state: ChatState) -> str:
        """Return the text of the message that started this turn.

        Args:
            state: The current graph state.

        Returns:
            The latest message's text (the Visitor's message during routing).
        """
        return state["messages"][-1].text

    def router(state: ChatState) -> dict[str, list[BaseMessage]]:
        """Entry node. Routing itself happens in ``choose_route``; state is unchanged.

        It exists as a node so the graph diagram and the live panel show the step.

        Args:
            state: The current graph state.

        Returns:
            An empty state update.
        """
        del state
        return {}

    def choose_route(state: ChatState) -> Route:
        """Pick the next node for this turn. Deterministic; never calls the LLM.

        Args:
            state: The current graph state.

        Returns:
            ``fallback_responder`` if the kill switch is on or an FAQ rule matches,
            otherwise ``assistant``.
        """
        if switch.is_on():
            return FALLBACK_NODE
        if match_rule(latest_visitor_text(state), rules, max_words=faq_max_words):
            return FALLBACK_NODE
        return ASSISTANT_NODE

    def fallback_responder(state: ChatState) -> dict[str, list[BaseMessage]]:
        """Answer from the matching FAQ rule, or with the generic answer. No LLM.

        Args:
            state: The current graph state.

        Returns:
            A state update that appends the Fallback Responder's reply.
        """
        rule = match_rule(latest_visitor_text(state), rules, max_words=faq_max_words)
        # No matching rule means we got here because the kill switch is on.
        answer = (
            rule_answer(rule)
            if rule is not None
            else generic_answer(portfolio_url=portfolio_url, contact_url=contact_url)
        )
        return {"messages": [answer.to_message()]}

    def assistant(state: ChatState) -> dict[str, list[BaseMessage]]:
        """Answer the latest Visitor message with the full conversation as context.

        Args:
            state: The current graph state.

        Returns:
            A state update that appends the model's reply.
        """
        # The system prompt is prepended on every call rather than stored in state,
        # so prompt changes apply to existing conversations too.
        reply = chat_model.invoke([system_message, *state["messages"]])
        return {"messages": [reply]}

    builder = StateGraph(ChatState)
    builder.add_node(ROUTER_NODE, router)  # pyright: ignore[reportUnknownMemberType]
    builder.add_node(FALLBACK_NODE, fallback_responder)  # pyright: ignore[reportUnknownMemberType]
    builder.add_node(ASSISTANT_NODE, assistant)  # pyright: ignore[reportUnknownMemberType]
    builder.add_edge(START, ROUTER_NODE)
    builder.add_conditional_edges(ROUTER_NODE, choose_route, [FALLBACK_NODE, ASSISTANT_NODE])
    builder.add_edge(FALLBACK_NODE, END)
    builder.add_edge(ASSISTANT_NODE, END)
    return builder.compile(checkpointer=checkpointer)  # pyright: ignore[reportUnknownMemberType]


def thread_config(conversation_id: str) -> RunnableConfig:
    """Return the run config that maps a conversation id to a checkpointer thread.

    Args:
        conversation_id: The conversation's id.

    Returns:
        A LangGraph config selecting that conversation's thread.
    """
    return {"configurable": {"thread_id": conversation_id}}


def ask(graph: ChatGraph, conversation_id: str, message: str) -> AIMessage:
    """Send one Visitor message to the graph and return the Assistant's reply.

    Args:
        graph: A compiled graph from ``build_graph``.
        conversation_id: The conversation (checkpointer thread) to continue.
        message: The Visitor's message.

    Returns:
        The Assistant's reply.

    Raises:
        RuntimeError: If the graph run did not end with an AI message.
    """
    result = graph.invoke(  # pyright: ignore[reportUnknownMemberType]
        {"messages": [HumanMessage(content=message)]},
        config=thread_config(conversation_id),
    )
    last = result["messages"][-1]
    if not isinstance(last, AIMessage):
        raise RuntimeError(f"Expected the graph to end with an AI message, got {type(last)}")
    return last
