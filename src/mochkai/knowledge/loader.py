"""Discover, parse and validate the retrievable files of a Knowledge Base.

Only markdown files inside the content folders (``work-history/``, ``projects/``,
``stories/`` and ``personal/``) are loaded. The Personality Profile
(``personality.md``), the off-limits list (``off-limits.md``) and the FAQ rules
(``faq.yaml``) live at the Knowledge Base root and are never loaded here, so they are
never embedded. Template files (a name starting with ``_``, or named exactly ``template.md``)
and ``README.md`` files are skipped too.
"""

from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from mochkai.knowledge.schemas import CONTENT_FOLDERS, ContentType, FrontMatter

# Files at the Knowledge Base root that are loaded at startup and never embedded.
NEVER_EMBEDDED: frozenset[str] = frozenset({"personality.md", "off-limits.md", "faq.yaml"})

FRONT_MATTER_DELIMITER = "---"


class KnowledgeBaseError(Exception):
    """Raised when the Knowledge Base cannot be loaded.

    The message lists every problem found, one per line, each naming its file.

    Attributes:
        problems: One human-readable message per problem.
    """

    def __init__(self, problems: list[str]) -> None:
        """Create the error from a list of problems.

        Args:
            problems: One message per problem, each naming the file it concerns.
        """
        self.problems = problems
        count = len(problems)
        header = f"Knowledge Base is invalid ({count} problem{'s' if count != 1 else ''}):"
        super().__init__("\n".join([header, *(f"  - {p}" for p in problems)]))


class FrontMatterError(ValueError):
    """Raised when a single file's front matter is missing, malformed or invalid."""


@dataclass(frozen=True)
class KnowledgeDocument:
    """One validated, retrievable Knowledge Base file.

    Attributes:
        source: Path relative to the Knowledge Base root, with ``/`` separators
            (e.g. ``projects/mochkai.md``). Used as the record's source id.
        front_matter: The validated front matter.
        body: The markdown body after the front matter.
    """

    source: str
    front_matter: FrontMatter
    body: str

    @property
    def content_type(self) -> ContentType:
        """The content type, decided by the folder the file lives in."""
        return self.front_matter.content_type


def split_front_matter(text: str) -> tuple[str, str]:
    """Split a markdown file into its YAML front matter and its body.

    Args:
        text: The full file contents.

    Returns:
        A ``(front_matter_yaml, body)`` tuple.

    Raises:
        FrontMatterError: If the file does not start with a ``---`` line or the
            closing ``---`` line is missing.
    """
    lines = text.lstrip("﻿").splitlines(keepends=True)
    if not lines or lines[0].strip() != FRONT_MATTER_DELIMITER:
        raise FrontMatterError("missing front matter (the file must start with '---')")
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == FRONT_MATTER_DELIMITER:
            return "".join(lines[1:index]), "".join(lines[index + 1 :])
    raise FrontMatterError("front matter is not closed (missing the closing '---' line)")


def _format_validation_error(error: ValidationError) -> str:
    """Render a Pydantic validation error as a short, single-line message.

    Args:
        error: The validation error raised for a front matter model.

    Returns:
        A ``; ``-separated list of ``field: message`` pairs.
    """
    parts: list[str] = []
    for detail in error.errors():
        location = ".".join(str(part) for part in detail["loc"]) or "(front matter)"
        parts.append(f"{location}: {detail['msg']}")
    return "; ".join(parts)


def parse_document(source: str, text: str, schema: type[FrontMatter]) -> KnowledgeDocument:
    """Parse and validate one Knowledge Base file.

    Args:
        source: The file's path relative to the Knowledge Base root.
        text: The file contents.
        schema: The front matter model for the file's content type.

    Returns:
        The validated document.

    Raises:
        FrontMatterError: If the front matter is missing, is not a YAML mapping or
            fails validation, or the body is empty.
    """
    raw_yaml, body = split_front_matter(text)
    try:
        data: object = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise FrontMatterError(f"front matter is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise FrontMatterError("front matter must be a YAML mapping of fields")
    try:
        front_matter = schema.model_validate(data)
    except ValidationError as exc:
        raise FrontMatterError(
            f"invalid {schema.content_type.value} front matter: {_format_validation_error(exc)}"
        ) from exc
    if not body.strip():
        raise FrontMatterError("the file has no content after the front matter")
    return KnowledgeDocument(source=source, front_matter=front_matter, body=body)


def is_skipped_file(path: Path) -> bool:
    """Tell whether a markdown file in a content folder is not part of the content.

    Args:
        path: The file path.

    Returns:
        True for ``README.md``, templates (name starts with ``_`` or the stem is
        exactly ``template``) and the never-embedded files. The system prompt loader
        (``mochkai.graph.prompt``) uses the same rule for Work History files.
    """
    name = path.name.lower()
    return (
        name == "readme.md"
        or name.startswith("_")
        or path.stem.lower() == "template"
        or name in NEVER_EMBEDDED
    )


def discover_sources(root: Path) -> list[tuple[str, Path, type[FrontMatter]]]:
    """List the retrievable markdown files under a Knowledge Base root.

    Args:
        root: The Knowledge Base root folder.

    Returns:
        ``(source, path, schema)`` tuples sorted by source, where ``source`` is the
        path relative to ``root`` with ``/`` separators.
    """
    found: list[tuple[str, Path, type[FrontMatter]]] = []
    for folder, schema in CONTENT_FOLDERS.items():
        folder_path = root / folder
        if not folder_path.is_dir():
            continue
        for path in folder_path.rglob("*.md"):
            if path.is_file() and not is_skipped_file(path):
                found.append((path.relative_to(root).as_posix(), path, schema))
    return sorted(found, key=lambda item: item[0])


def load_knowledge_base(root: Path) -> list[KnowledgeDocument]:
    """Load and validate every retrievable file in a Knowledge Base.

    All files are checked before failing, so the error reports every problem at once.

    Args:
        root: The Knowledge Base root folder.

    Returns:
        The validated documents, sorted by source.

    Raises:
        KnowledgeBaseError: If ``root`` is not a folder, or any file is unreadable or
            has missing or invalid front matter.
    """
    if not root.is_dir():
        raise KnowledgeBaseError([f"{root}: Knowledge Base folder does not exist"])
    documents: list[KnowledgeDocument] = []
    problems: list[str] = []
    for source, path, schema in discover_sources(root):
        try:
            text = path.read_text(encoding="utf-8")
            documents.append(parse_document(source, text, schema))
        except (FrontMatterError, OSError, UnicodeDecodeError) as exc:
            problems.append(f"{source}: {exc}")
    if problems:
        raise KnowledgeBaseError(problems)
    return documents
