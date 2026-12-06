"""FAQ matching and the Fallback Responder's answers. No LLM is involved.

Matching rules:

- The message and every phrase are normalized the same way (see ``tokenize``).
- Only short messages (at most ``max_words`` words) are FAQ-eligible, so a long,
  complex question that happens to contain a keyword still reaches the Assistant.
- A phrase matches when its words appear in the message contiguously, as whole words.
- Rules are checked in file order and the first rule with a matching phrase wins.

Fallback replies are ``AIMessage`` objects. The text holds the answer followed by a
markdown list of its links, so the conversation history reads naturally; the same
links are also in ``response_metadata`` as ``{"route": "fallback", "rule": ...,
"links": [{"label": ..., "url": ...}]}`` for clients that render them as buttons.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from langchain_core.messages import AIMessage, BaseMessage

from mochkai.fallback.rules import FaqRule
from mochkai.fallback.text import contains_phrase, tokenize

DEFAULT_FAQ_MAX_WORDS = 12
"""Longest message, in words, that the router will try to answer from an FAQ rule."""

DEFAULT_PORTFOLIO_URL = "https://example.com"
"""Placeholder portfolio URL for the generic answer; set ``MOCHKAI_PORTFOLIO_URL``."""

DEFAULT_CONTACT_URL = "https://example.com/contact"
"""Placeholder contact page for the generic answer; set ``MOCHKAI_CONTACT_URL``."""

FALLBACK_ROUTE = "fallback"
"""The ``route`` value in a Fallback Responder reply's ``response_metadata``."""

GENERIC_ANSWER = (
    "I'm temporarily limited to basic answers, so I can't answer that one right now. "
    "You can browse the portfolio, or get in touch through the contact page."
)


@dataclass(frozen=True)
class FallbackLink:
    """A link shown with a Fallback Responder answer.

    Attributes:
        label: The link text.
        url: The target URL.
    """

    label: str
    url: str


@dataclass(frozen=True)
class FallbackAnswer:
    """A Fallback Responder answer before it becomes a message.

    Attributes:
        text: The answer text (markdown).
        links: Links shown with the answer.
        rule_id: The FAQ rule that produced it, or ``None`` for the generic answer.
    """

    text: str
    links: tuple[FallbackLink, ...] = ()
    rule_id: str | None = None

    def to_message(self) -> AIMessage:
        """Render the answer as a reply message.

        Returns:
            An ``AIMessage`` whose text ends with a markdown list of the links and
            whose ``response_metadata`` carries the route, rule id and links.
        """
        content = self.text
        if self.links:
            content += "\n\n" + "\n".join(f"- [{link.label}]({link.url})" for link in self.links)
        return AIMessage(
            content=content,
            response_metadata={
                "route": FALLBACK_ROUTE,
                "rule": self.rule_id,
                "links": [{"label": link.label, "url": link.url} for link in self.links],
            },
        )


def match_rule(
    message: str, rules: Sequence[FaqRule], *, max_words: int = DEFAULT_FAQ_MAX_WORDS
) -> FaqRule | None:
    """Find the FAQ rule that answers a Visitor message, if any.

    Args:
        message: The Visitor's message.
        rules: The FAQ rules, in file order.
        max_words: Messages longer than this are never matched.

    Returns:
        The first rule with a phrase found in the message, or ``None``.
    """
    words = tokenize(message)
    if not words or len(words) > max_words:
        return None
    for rule in rules:
        if any(contains_phrase(words, phrase) for phrase in rule.phrase_tokens):
            return rule
    return None


def rule_answer(rule: FaqRule) -> FallbackAnswer:
    """Build the answer for a matched FAQ rule.

    Args:
        rule: The matched rule.

    Returns:
        The rule's answer and links.
    """
    links = tuple(FallbackLink(label=link.label, url=str(link.url)) for link in rule.links)
    return FallbackAnswer(text=rule.answer, links=links, rule_id=rule.id)


def generic_answer(*, portfolio_url: str, contact_url: str) -> FallbackAnswer:
    """Build the answer given while the kill switch is on and no FAQ rule matches.

    Args:
        portfolio_url: The portfolio's home page.
        contact_url: The portfolio's contact page.

    Returns:
        An answer saying the Assistant is limited, linking the portfolio and contact page.
    """
    return FallbackAnswer(
        text=GENERIC_ANSWER,
        links=(
            FallbackLink(label="Portfolio", url=portfolio_url),
            FallbackLink(label="Contact page", url=contact_url),
        ),
    )


def is_fallback_reply(message: BaseMessage) -> bool:
    """Report whether a reply came from the Fallback Responder.

    Args:
        message: A message from the conversation.

    Returns:
        ``True`` if the message is a Fallback Responder reply.
    """
    if not isinstance(message, AIMessage):
        return False
    return message.response_metadata.get("route") == FALLBACK_ROUTE
