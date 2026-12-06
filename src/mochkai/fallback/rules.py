"""FAQ rules: the Owner-written ``knowledge/faq.yaml`` that drives the Fallback Responder.

The file format (version 1)::

    version: 1
    rules:
      - id: tech-stack            # unique slug
        match:                    # keyword phrases; any one of them triggers the rule
          - "tech stack"
          - "technologies"
        answer: "..."             # markdown, third person about the Owner
        links:                    # optional
          - label: "GitHub"
            url: "https://github.com/..."

Unknown keys are rejected, ids must be unique slugs, phrases must contain at least
one word and link URLs must be http(s). A malformed file raises ``FaqRulesError``
naming the file and the rule. Phrases are plain words, not regexes, so the file stays
safe and easy for the Owner to edit. Matching is in ``mochkai.fallback.responder``.
"""

from pathlib import Path
from typing import Annotated, Literal, Self, cast

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from mochkai.fallback.text import tokenize
from mochkai.knowledge.schemas import Link, NonEmptyStr

# A lowercase slug such as ``tech-stack``.
RuleId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]


class FaqRulesError(ValueError):
    """Raised when an FAQ rules file is missing required content or is malformed."""


class FaqRule(BaseModel):
    """One FAQ rule: keyword phrases, the answer they trigger and optional links.

    Attributes:
        id: Unique slug naming the rule (shown in errors and traces).
        match: Keyword phrases. The rule matches when any phrase appears in the
            Visitor's message as whole words.
        answer: The answer, as markdown, about the Owner in third person.
        links: Resources shown with the answer.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: RuleId
    match: list[NonEmptyStr] = Field(min_length=1)
    answer: NonEmptyStr
    links: list[Link] = Field(default_factory=list[Link])

    @field_validator("match")
    @classmethod
    def _phrases_have_words(cls, phrases: list[str]) -> list[str]:
        """Reject phrases that normalize to nothing (e.g. only punctuation).

        Args:
            phrases: The rule's keyword phrases.

        Returns:
            The phrases, unchanged.

        Raises:
            ValueError: If a phrase has no letters or digits.
        """
        for phrase in phrases:
            if not tokenize(phrase):
                raise ValueError(f"phrase {phrase!r} has no letters or digits")
        return phrases

    @property
    def phrase_tokens(self) -> list[list[str]]:
        """The rule's phrases, each normalized and split into words."""
        return [tokenize(phrase) for phrase in self.match]


class FaqRuleSet(BaseModel):
    """The whole FAQ rules file.

    Attributes:
        version: Format version; only ``1`` exists.
        rules: The rules, checked in file order.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]
    rules: list[FaqRule]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        """Reject duplicate rule ids.

        Returns:
            The validated rule set.

        Raises:
            ValueError: If two rules share an id.
        """
        seen: set[str] = set()
        for rule in self.rules:
            if rule.id in seen:
                raise ValueError(f"duplicate rule id {rule.id!r}")
            seen.add(rule.id)
        return self


def _describe_location(location: tuple[int | str, ...], raw_rules: object) -> str:
    """Turn a Pydantic error location into a readable one that names the rule.

    Args:
        location: The error's ``loc``, e.g. ``("rules", 2, "match")``.
        raw_rules: The ``rules`` value as parsed from YAML, used to look up ids.

    Returns:
        A description such as ``rule 'tech-stack' (rules[2]): match``.
    """
    if len(location) >= 2 and location[0] == "rules" and isinstance(location[1], int):
        index = location[1]
        rule_id: object = None
        if isinstance(raw_rules, list):
            entries = cast(list[object], raw_rules)
            entry = entries[index] if index < len(entries) else None
            if isinstance(entry, dict):
                rule_id = cast(dict[str, object], entry).get("id")
        name = f"rule {rule_id!r} (rules[{index}])" if rule_id else f"rules[{index}]"
        field = ".".join(str(part) for part in location[2:])
        return f"{name}: {field}" if field else name
    return ".".join(str(part) for part in location) or "(file)"


def parse_faq_rules(text: str, *, source: str = "faq.yaml") -> FaqRuleSet:
    """Parse and validate the contents of an FAQ rules file.

    Args:
        text: The YAML text.
        source: The file name used in error messages.

    Returns:
        The validated rules.

    Raises:
        FaqRulesError: If the text is not valid YAML, not a mapping, or fails
            validation. The message names the file and, where possible, the rule.
    """
    try:
        data: object = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise FaqRulesError(f"{source}: not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise FaqRulesError(f"{source}: must be a YAML mapping with 'version' and 'rules'")
    try:
        return FaqRuleSet.model_validate(data)
    except ValidationError as exc:
        raw_rules = cast(dict[str, object], data).get("rules")
        problems = [
            f"{_describe_location(detail['loc'], raw_rules)}: {detail['msg']}"
            for detail in exc.errors()
        ]
        raise FaqRulesError(f"{source} is invalid: " + "; ".join(problems)) from exc


def load_faq_rules(path: Path) -> FaqRuleSet:
    """Read and validate an FAQ rules file.

    Args:
        path: Path to the file, normally ``knowledge/faq.yaml``.

    Returns:
        The validated rules.

    Raises:
        FileNotFoundError: If the file does not exist.
        FaqRulesError: If the file is malformed (see ``parse_faq_rules``).
    """
    return parse_faq_rules(path.read_text(encoding="utf-8"), source=str(path))
