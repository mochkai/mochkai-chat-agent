"""Keyword router and Fallback Responder for FAQ rules and the kill switch.

Added in milestone 3 (Router and Fallback Responder). The graph's ``router`` node
uses ``match_rule`` and a ``KillSwitch``; the ``fallback_responder`` node answers
with ``rule_answer`` or ``generic_answer`` and never calls the LLM.
"""

from mochkai.fallback.kill_switch import KillSwitch, StaticKillSwitch
from mochkai.fallback.responder import (
    DEFAULT_CONTACT_URL,
    DEFAULT_FAQ_MAX_WORDS,
    DEFAULT_PORTFOLIO_URL,
    FALLBACK_ROUTE,
    FallbackAnswer,
    FallbackLink,
    generic_answer,
    is_fallback_reply,
    match_rule,
    rule_answer,
)
from mochkai.fallback.rules import (
    FaqRule,
    FaqRulesError,
    FaqRuleSet,
    load_faq_rules,
    parse_faq_rules,
)

__all__ = [
    "DEFAULT_CONTACT_URL",
    "DEFAULT_FAQ_MAX_WORDS",
    "DEFAULT_PORTFOLIO_URL",
    "FALLBACK_ROUTE",
    "FallbackAnswer",
    "FallbackLink",
    "FaqRule",
    "FaqRuleSet",
    "FaqRulesError",
    "KillSwitch",
    "StaticKillSwitch",
    "generic_answer",
    "is_fallback_reply",
    "load_faq_rules",
    "match_rule",
    "parse_faq_rules",
    "rule_answer",
]
