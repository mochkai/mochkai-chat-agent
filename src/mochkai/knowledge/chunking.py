"""Split a Knowledge Base markdown body into chunks for embedding.

Strategy (see ``docs/adr/0003-heading-based-chunking.md``):

1. Split the body into sections at every markdown heading (``#`` to ``######``),
   ignoring ``#`` lines inside fenced code blocks. Each section remembers its heading
   path, e.g. ``Acme Corp > Highlights``.
2. A section that fits the token budget (about 500 tokens) becomes one chunk. A larger
   section is split on paragraph boundaries, packing paragraphs greedily; a single
   paragraph that is still too large is split on word boundaries.
3. Every chunk's text starts with the file's title and the heading path, so a chunk
   still makes sense on its own when it is embedded and when it is retrieved.

Tokens are estimated as one token per four characters, which needs no tokenizer and no
network and is close enough for a budget that only has to be approximate.
"""

import math
import re
from dataclasses import dataclass

DEFAULT_MAX_TOKENS = 500
CHARS_PER_TOKEN = 4

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_BLANK_LINES = re.compile(r"\n\s*\n")


@dataclass(frozen=True)
class Chunk:
    """One piece of a Knowledge Base file, ready to embed.

    Attributes:
        index: Position of the chunk within its file, starting at 0.
        heading: The heading path the chunk sits under (``A > B``), or ``""`` for text
            before the first heading.
        text: The text to embed and to return on retrieval, including the title and
            heading path as a header.
    """

    index: int
    heading: str
    text: str


def estimate_tokens(text: str) -> int:
    """Estimate the number of tokens in a text without a tokenizer.

    Args:
        text: Any text.

    Returns:
        ``ceil(len(text) / 4)``, a common approximation for English text.
    """
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def split_sections(body: str) -> list[tuple[tuple[str, ...], str]]:
    """Split a markdown body into sections at its headings.

    Args:
        body: The markdown body (without front matter).

    Returns:
        ``(heading_path, content)`` pairs in document order. Sections whose content is
        blank (for example a heading directly followed by a sub-heading) are dropped.
    """
    sections: list[tuple[tuple[str, ...], list[str]]] = [((), [])]
    stack: list[tuple[int, str]] = []
    fence = ""  # the opening fence marker while inside a code block, else ""
    for line in body.splitlines():
        fence_match = _FENCE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not fence:
                fence = marker
            # Only a fence of the same character and at least the same length closes it.
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = ""
        match = None if fence else _HEADING.match(line)
        if match is None:
            sections[-1][1].append(line)
            continue
        level, title = len(match.group(1)), match.group(2)
        # Close every open heading at the same or a deeper level, then open this one.
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        sections.append((tuple(text for _, text in stack), []))
    return [(path, "\n".join(lines).strip()) for path, lines in sections if "".join(lines).strip()]


def _split_words(text: str, budget_chars: int) -> list[str]:
    """Split text on word boundaries into pieces of at most ``budget_chars``.

    Args:
        text: The text to split.
        budget_chars: Maximum characters per piece (a single longer word is kept whole).

    Returns:
        The pieces, in order.
    """
    pieces: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if current and len(candidate) > budget_chars:
            pieces.append(current)
            current = word
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def _pack(content: str, budget_chars: int) -> list[str]:
    """Pack a section's paragraphs into pieces of at most ``budget_chars``.

    Args:
        content: The section content.
        budget_chars: Maximum characters per piece.

    Returns:
        The pieces, in order. Content that already fits is returned as one piece.
    """
    if len(content) <= budget_chars:
        return [content]
    paragraphs: list[str] = []
    for paragraph in _BLANK_LINES.split(content):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        # Oversized paragraphs fall back to word-boundary splitting.
        if len(paragraph) > budget_chars:
            paragraphs.extend(_split_words(paragraph, budget_chars))
        else:
            paragraphs.append(paragraph)
    pieces: list[str] = []
    current = ""
    for paragraph in paragraphs:
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if current and len(candidate) > budget_chars:
            pieces.append(current)
            current = paragraph
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def chunk_markdown(title: str, body: str, max_tokens: int = DEFAULT_MAX_TOKENS) -> list[Chunk]:
    """Chunk a Knowledge Base markdown body by heading, within a token budget.

    Args:
        title: The file's title, used in every chunk's header.
        body: The markdown body (without front matter).
        max_tokens: Approximate maximum tokens per chunk, header included.

    Returns:
        The chunks in document order, with consecutive indexes from 0.

    Raises:
        ValueError: If ``max_tokens`` leaves no room for content after the header.
    """
    chunks: list[Chunk] = []
    for path, content in split_sections(body):
        heading = " > ".join(path)
        header = f"{title} — {heading}" if heading else title
        # Budget left for content once the header and the blank line are counted.
        budget_chars = max_tokens * CHARS_PER_TOKEN - len(header) - 2
        if budget_chars <= 0:
            raise ValueError(f"max_tokens={max_tokens} is too small for the header {header!r}")
        for piece in _pack(content, budget_chars):
            chunks.append(Chunk(index=len(chunks), heading=heading, text=f"{header}\n\n{piece}"))
    return chunks
