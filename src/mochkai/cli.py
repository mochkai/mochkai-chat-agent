"""Local command-line chat with the Assistant, against real Bedrock.

Run it with ``uv run mochkai-chat``. Settings come from ``MOCHKAI_*`` environment
variables (see ``mochkai.settings``); the command-line flags override a few of
them. LangSmith tracing turns on when ``LANGSMITH_TRACING=true`` and
``LANGSMITH_API_KEY`` are set in the environment.
"""

import argparse
import logging
import os
import sys
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from langgraph.checkpoint.memory import InMemorySaver

from mochkai.graph import ChatGraph, ask, build_graph, build_system_prompt, load_prompt_knowledge
from mochkai.llm import make_chat_model
from mochkai.settings import Settings

logger = logging.getLogger(__name__)

QUIT_COMMANDS = frozenset({"/quit", "/exit"})
NEW_COMMAND = "/new"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse the command-line arguments.

    Args:
        argv: Arguments to parse, or ``None`` to use ``sys.argv``.

    Returns:
        The parsed arguments.
    """
    parser = argparse.ArgumentParser(
        prog="mochkai-chat",
        description="Chat with the Mochkai Assistant locally, against Amazon Bedrock.",
    )
    parser.add_argument(
        "--model",
        choices=["haiku", "sonnet"],
        help="Claude model family (default: MOCHKAI_MODEL, or haiku).",
    )
    parser.add_argument(
        "--conversation-id",
        help="Conversation id (checkpointer thread). Defaults to a new random id.",
    )
    parser.add_argument(
        "--knowledge-dir",
        type=Path,
        help="Knowledge Base folder (default: MOCHKAI_KNOWLEDGE_DIR, or ./knowledge).",
    )
    return parser.parse_args(argv)


def load_settings(args: argparse.Namespace) -> Settings:
    """Load settings from the environment and apply command-line overrides.

    Args:
        args: Parsed command-line arguments.

    Returns:
        The effective settings.
    """
    settings = Settings()
    overrides: dict[str, object] = {}
    if args.model:
        overrides["model"] = args.model
    if args.knowledge_dir:
        overrides["knowledge_dir"] = args.knowledge_dir
    # model_validate re-runs validation on the merged values.
    return Settings.model_validate(settings.model_dump() | overrides) if overrides else settings


def tracing_enabled() -> bool:
    """Report whether LangSmith tracing is switched on by the environment.

    Returns:
        ``True`` if ``LANGSMITH_TRACING`` (or the legacy ``LANGCHAIN_TRACING_V2``)
        is ``true``.
    """
    flag = os.environ.get("LANGSMITH_TRACING") or os.environ.get("LANGCHAIN_TRACING_V2", "")
    return flag.strip().lower() == "true"


def chat_loop(
    graph: ChatGraph,
    conversation_id: str,
    *,
    read: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
) -> None:
    """Run the interactive loop until the Visitor quits.

    ``/new`` starts a fresh conversation; ``/quit``, ``/exit`` or end of input stops.

    Args:
        graph: The compiled Assistant graph.
        conversation_id: The conversation to start in.
        read: Prompts for and returns one line of input.
        write: Prints one line of output.
    """
    write(f"Conversation {conversation_id}. Type /new for a new one, /quit to leave.")
    while True:
        try:
            message = read("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            write("")
            return
        if not message:
            continue
        if message in QUIT_COMMANDS:
            return
        if message == NEW_COMMAND:
            conversation_id = str(uuid.uuid4())
            write(f"Conversation {conversation_id}.")
            continue
        try:
            reply = ask(graph, conversation_id, message)
        except (BotoCoreError, ClientError) as error:
            # Bedrock or credential problems: report and keep the session alive.
            logger.debug("Bedrock call failed", exc_info=True)
            write(f"error: Bedrock call failed: {error}")
            continue
        write(f"assistant> {reply.text}")


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``mochkai-chat`` command.

    Args:
        argv: Command-line arguments, or ``None`` to use ``sys.argv``.

    Returns:
        The process exit code.
    """
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    settings = load_settings(args)

    try:
        knowledge = load_prompt_knowledge(settings.knowledge_dir)
    except FileNotFoundError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    graph = build_graph(
        chat_model=make_chat_model(settings),
        system_prompt=build_system_prompt(
            knowledge, owner_name=settings.owner_name, contact_url=settings.contact_url
        ),
        checkpointer=InMemorySaver(),
    )
    print(
        f"Model: {settings.chat_model_id} ({settings.aws_region}). "
        f"LangSmith tracing: {'on' if tracing_enabled() else 'off'}."
    )
    chat_loop(graph, args.conversation_id or str(uuid.uuid4()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
