"""The ``VectorStore`` interface and its in-memory implementation.

The production implementation (S3 Vectors) comes in a later ticket; the in-memory one
is used by tests and by local ingest runs. Keeping the interface small is what lets
pgvector replace S3 Vectors later (ADR-0001).
"""

import math
from collections.abc import Iterable, Sequence
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from mochkai.knowledge.schemas import MetadataValue

SOURCE_KEY = "source"


class VectorRecord(BaseModel):
    """One embedded chunk stored in a ``VectorStore``.

    Attributes:
        id: Unique record id (``<source>#<chunk index>`` for Knowledge Base chunks).
        vector: The embedding.
        text: The chunk text returned on retrieval.
        metadata: Metadata about the chunk. Must contain a string ``source`` key, the
            Knowledge Base file the chunk came from.
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    vector: list[float] = Field(min_length=1)
    text: str
    metadata: dict[str, MetadataValue]

    @model_validator(mode="after")
    def _require_source(self) -> "VectorRecord":
        """Check that the metadata names the record's source.

        Returns:
            The record, unchanged.

        Raises:
            ValueError: If ``metadata["source"]`` is missing or not a non-empty string.
        """
        source = self.metadata.get(SOURCE_KEY)
        if not isinstance(source, str) or not source:
            raise ValueError("metadata must contain a non-empty string 'source'")
        return self

    @property
    def source(self) -> str:
        """The Knowledge Base file the record came from."""
        source = self.metadata[SOURCE_KEY]
        assert isinstance(source, str)  # guaranteed by _require_source
        return source


class ScoredChunk(BaseModel):
    """A record returned by a query, with its similarity score.

    Attributes:
        id: The record id.
        text: The chunk text.
        metadata: The record metadata, including ``source``.
        score: Cosine similarity with the query vector, from -1 to 1 (higher is closer).
    """

    model_config = ConfigDict(frozen=True)

    id: str
    text: str
    metadata: dict[str, MetadataValue]
    score: float


class VectorStore(Protocol):
    """Storage and similarity search for embedded Knowledge Base chunks."""

    def upsert(self, records: Sequence[VectorRecord]) -> None:
        """Insert records, replacing any existing record with the same id.

        Args:
            records: The records to store.
        """
        ...

    def delete_by_source(self, source: str) -> None:
        """Delete every record whose ``source`` metadata equals ``source``.

        Args:
            source: The Knowledge Base file whose records are removed.
        """
        ...

    def list_sources(self) -> set[str]:
        """List the sources that currently have records.

        Returns:
            The distinct ``source`` values in the store.
        """
        ...

    def query(self, vector: Sequence[float], k: int) -> list[ScoredChunk]:
        """Find the records closest to a vector by cosine similarity.

        Args:
            vector: The query embedding.
            k: Maximum number of results.

        Returns:
            Up to ``k`` chunks, highest score first.
        """
        ...


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute the cosine similarity of two vectors.

    Args:
        a: First vector.
        b: Second vector, of the same length.

    Returns:
        The cosine similarity, or 0.0 if either vector has zero length.

    Raises:
        ValueError: If the vectors have different dimensions.
    """
    if len(a) != len(b):
        raise ValueError(f"vector dimensions differ: {len(a)} != {len(b)}")
    norm = math.sqrt(math.fsum(x * x for x in a)) * math.sqrt(math.fsum(y * y for y in b))
    if norm == 0.0:
        return 0.0
    return math.fsum(x * y for x, y in zip(a, b, strict=True)) / norm


class InMemoryVectorStore:
    """A ``VectorStore`` held in a dict, with brute-force cosine search.

    Suitable for tests and local runs; the contents are lost when the process exits.
    """

    def __init__(self, records: Iterable[VectorRecord] = ()) -> None:
        """Create the store, optionally pre-loaded with records.

        Args:
            records: Initial records.
        """
        self._records: dict[str, VectorRecord] = {}
        self.upsert(list(records))

    def upsert(self, records: Sequence[VectorRecord]) -> None:
        """Insert records, replacing any existing record with the same id.

        Args:
            records: The records to store.
        """
        for record in records:
            self._records[record.id] = record

    def delete_by_source(self, source: str) -> None:
        """Delete every record whose ``source`` metadata equals ``source``.

        Args:
            source: The Knowledge Base file whose records are removed.
        """
        stale = [rid for rid, record in self._records.items() if record.source == source]
        for rid in stale:
            del self._records[rid]

    def list_sources(self) -> set[str]:
        """List the sources that currently have records.

        Returns:
            The distinct ``source`` values in the store.
        """
        return {record.source for record in self._records.values()}

    def query(self, vector: Sequence[float], k: int) -> list[ScoredChunk]:
        """Find the records closest to a vector by cosine similarity.

        Args:
            vector: The query embedding.
            k: Maximum number of results; must be positive.

        Returns:
            Up to ``k`` chunks, highest score first (ties broken by id).

        Raises:
            ValueError: If ``k`` is not positive or a stored vector has a different
                dimension from ``vector``.
        """
        if k <= 0:
            raise ValueError(f"k must be positive, got {k}")
        scored = [
            ScoredChunk(
                id=record.id,
                text=record.text,
                metadata=record.metadata,
                score=cosine_similarity(vector, record.vector),
            )
            for record in self._records.values()
        ]
        scored.sort(key=lambda chunk: (-chunk.score, chunk.id))
        return scored[:k]

    def records(self) -> list[VectorRecord]:
        """Return every stored record, sorted by id (for inspection and tests).

        Returns:
            The stored records.
        """
        return sorted(self._records.values(), key=lambda record: record.id)
