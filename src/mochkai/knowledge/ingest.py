"""Ingest a Knowledge Base folder into a ``VectorStore``.

Ingest validates every file, chunks it by heading, embeds each chunk and then replaces
each source's records in the store. Nothing in the store changes until every file has
been validated and embedded, so a malformed file or an embedding failure leaves the
store as it was.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path

from mochkai.knowledge.chunking import DEFAULT_MAX_TOKENS, Chunk, chunk_markdown, estimate_tokens
from mochkai.knowledge.embedders import Embedder
from mochkai.knowledge.loader import KnowledgeDocument, load_knowledge_base
from mochkai.knowledge.schemas import MetadataValue
from mochkai.knowledge.vector_store import SOURCE_KEY, VectorRecord, VectorStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChunkReport:
    """What was stored for one chunk.

    Attributes:
        id: The record id.
        heading: The heading path of the chunk.
        tokens: Estimated tokens in the chunk text.
    """

    id: str
    heading: str
    tokens: int


@dataclass(frozen=True)
class SourceReport:
    """What was stored for one Knowledge Base file.

    Attributes:
        source: The file path relative to the Knowledge Base root.
        content_type: The file's content type.
        chunks: The chunks stored for the file.
    """

    source: str
    content_type: str
    chunks: list[ChunkReport]


@dataclass(frozen=True)
class IngestReport:
    """The result of one ingest run.

    Attributes:
        sources: One entry per ingested file, sorted by source.
        removed_sources: Sources that had records but no longer exist in the
            Knowledge Base, whose records were deleted.
    """

    sources: list[SourceReport] = field(default_factory=list[SourceReport])
    removed_sources: list[str] = field(default_factory=list[str])

    @property
    def record_count(self) -> int:
        """Total number of records written."""
        return sum(len(source.chunks) for source in self.sources)


def chunk_id(source: str, index: int) -> str:
    """Build the record id of a chunk.

    Args:
        source: The file path relative to the Knowledge Base root.
        index: The chunk's position in the file.

    Returns:
        ``<source>#<index>``, e.g. ``projects/mochkai.md#0``.
    """
    return f"{source}#{index}"


def chunk_metadata(document: KnowledgeDocument, chunk: Chunk) -> dict[str, MetadataValue]:
    """Build the metadata stored with one chunk.

    Args:
        document: The file the chunk came from.
        chunk: The chunk.

    Returns:
        The front matter fields plus ``source``, ``content_type``, ``heading`` and
        ``chunk_index``.
    """
    metadata = document.front_matter.to_metadata()
    metadata.update(
        {
            SOURCE_KEY: document.source,
            "content_type": document.content_type.value,
            "heading": chunk.heading,
            "chunk_index": chunk.index,
        }
    )
    return metadata


def build_records(
    document: KnowledgeDocument, embedder: Embedder, max_tokens: int = DEFAULT_MAX_TOKENS
) -> list[VectorRecord]:
    """Chunk and embed one Knowledge Base file.

    Args:
        document: The validated file.
        embedder: Turns each chunk's text into a vector.
        max_tokens: Approximate maximum tokens per chunk.

    Returns:
        One record per chunk, in chunk order.
    """
    return [
        VectorRecord(
            id=chunk_id(document.source, chunk.index),
            vector=embedder.embed(chunk.text),
            text=chunk.text,
            metadata=chunk_metadata(document, chunk),
        )
        for chunk in chunk_markdown(document.front_matter.title, document.body, max_tokens)
    ]


def ingest(
    root: Path,
    embedder: Embedder,
    store: VectorStore,
    *,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> IngestReport:
    """Ingest a Knowledge Base folder into a ``VectorStore``.

    Each source's old records are deleted before its new records are upserted, so
    re-running ingest replaces content instead of duplicating it, and chunks of edited
    or removed sections disappear. Sources that no longer exist lose their records.
    The Personality Profile, the off-limits list and the FAQ rules are never embedded.

    Args:
        root: The Knowledge Base root folder (e.g. ``knowledge/``).
        embedder: Turns chunk text into vectors.
        store: Where the records are written.
        max_tokens: Approximate maximum tokens per chunk.

    Returns:
        A report of what was stored and removed.

    Raises:
        KnowledgeBaseError: If any file has missing or invalid front matter. The store
            is not changed.
    """
    documents = load_knowledge_base(root)
    # Embed everything before touching the store, so a failure leaves it unchanged.
    prepared = [(document, build_records(document, embedder, max_tokens)) for document in documents]

    current = {document.source for document in documents}
    removed = sorted(store.list_sources() - current)
    for source in removed:
        store.delete_by_source(source)
        logger.info("removed records of deleted source %s", source)

    reports: list[SourceReport] = []
    for document, records in prepared:
        store.delete_by_source(document.source)
        store.upsert(records)
        logger.info("stored %d chunk(s) for %s", len(records), document.source)
        reports.append(
            SourceReport(
                source=document.source,
                content_type=document.content_type.value,
                chunks=[
                    ChunkReport(
                        id=record.id,
                        heading=str(record.metadata["heading"]),
                        tokens=estimate_tokens(record.text),
                    )
                    for record in records
                ],
            )
        )
    return IngestReport(sources=reports, removed_sources=removed)
