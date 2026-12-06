"""Test doubles shared by the graph-seam tests."""

from collections.abc import Sequence
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class ScriptedChatModel(BaseChatModel):
    """A fake chat model that returns scripted replies and records what it was sent.

    Replies are returned in order; once the script runs out, the last one repeats.
    """

    replies: Sequence[str] = ("ok",)
    calls: list[list[BaseMessage]] = Field(default_factory=list[list[BaseMessage]])

    @property
    def _llm_type(self) -> str:
        return "scripted-fake"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,  # Any: mirrors BaseChatModel._generate's signature.
    ) -> ChatResult:
        self.calls.append(list(messages))
        reply = self.replies[min(len(self.calls), len(self.replies)) - 1]
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=reply))])

    def texts_sent(self, call: int) -> list[str]:
        """Return the text of every message sent in the given call (0-based)."""
        return [message.text for message in self.calls[call]]
