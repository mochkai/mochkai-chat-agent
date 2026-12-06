"""Text normalization shared by FAQ rule validation and matching.

The Visitor's message and every FAQ phrase go through the same steps, so a phrase
matches regardless of case, Unicode look-alikes, apostrophes or punctuation.
"""

import re
import unicodedata

# Apostrophes are dropped (not turned into spaces) so "what's" becomes "whats".
_APOSTROPHES = re.compile(r"['\u2018\u2019\u02bc`]")
# Everything that is not a letter, digit or whitespace becomes a word break.
_NON_WORD = re.compile(r"[\W_]+")


def tokenize(text: str) -> list[str]:
    """Normalize text and split it into words.

    Steps: Unicode NFKC, lowercase, apostrophes removed, any other punctuation
    turned into a space, then split on whitespace.

    Args:
        text: Any text, such as a Visitor message or an FAQ phrase.

    Returns:
        The normalized words, in order. Empty if the text has no letters or digits.
    """
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = _APOSTROPHES.sub("", normalized)
    return _NON_WORD.sub(" ", normalized).split()


def contains_phrase(words: list[str], phrase: list[str]) -> bool:
    """Report whether ``phrase`` appears in ``words`` as a contiguous run of whole words.

    Args:
        words: The tokenized message.
        phrase: The tokenized phrase. An empty phrase never matches.

    Returns:
        ``True`` if the phrase's words appear next to each other, in order.
    """
    size = len(phrase)
    if size == 0:
        return False
    return any(words[start : start + size] == phrase for start in range(len(words) - size + 1))
