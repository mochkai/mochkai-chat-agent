"""The graph factory: assembles the Assistant's LangGraph graph from its dependencies.

Every external dependency is passed in as a keyword argument, so tests can swap
in fakes (the graph seam) and production code can pass real Bedrock and DynamoDB
clients. Later milestones add the embedder, VectorStore, FAQ rules and
kill-switch reader as further keyword-only arguments with defaults, so existing
callers keep working.
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver

# langgraph ships without a py.typed marker and some of its generics resolve to
# Unknown under strict pyright, so its calls are confined to this module and the
# few unavoidable diagnostics are silenced line by line.
from langgraph.graph import END, START, MessagesState, StateGraph  # pyright: ignore[reportMissingTypeStubs]
from langgraph.graph.state import CompiledStateGraph  # pyright: ignore[reportMissingTypeStubs]

ASSISTANT_NODE = "assistant"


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
) -> ChatGraph:
    """Build and compile the Assistant graph.

    Args:
        chat_model: The LLM the ``assistant`` node calls (Bedrock in production,
            a scripted fake in tests).
        system_prompt: The system prompt, normally from ``build_system_prompt``.
        checkpointer: Conversation memory. One thread per conversation id; pass
            ``None`` for a stateless graph.

    Returns:
        The compiled graph. Invoke it with ``{"messages": [...]}`` and a config of
        ``{"configurable": {"thread_id": conversation_id}}``.
    """
    system_message = SystemMessage(content=system_prompt)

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
    builder.add_node(ASSISTANT_NODE, assistant)  # pyright: ignore[reportUnknownMemberType]
    builder.add_edge(START, ASSISTANT_NODE)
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
