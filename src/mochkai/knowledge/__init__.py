"""Knowledge Base loading, chunking, embedding and the ``VectorStore`` interface.

The public entry point is :func:`ingest`, which validates a Knowledge Base folder,
chunks every retrievable file by heading, embeds the chunks and replaces each source's
records in a :class:`VectorStore`.
"""

from mochkai.knowledge.embedders import Embedder, FakeEmbedder, TitanEmbedder
from mochkai.knowledge.ingest import IngestReport, SourceReport, ingest
from mochkai.knowledge.loader import KnowledgeBaseError
from mochkai.knowledge.schemas import ContentType
from mochkai.knowledge.vector_store import (
    InMemoryVectorStore,
    ScoredChunk,
    VectorRecord,
    VectorStore,
)

__all__ = [
    "ContentType",
    "Embedder",
    "FakeEmbedder",
    "InMemoryVectorStore",
    "IngestReport",
    "KnowledgeBaseError",
    "ScoredChunk",
    "SourceReport",
    "TitanEmbedder",
    "VectorRecord",
    "VectorStore",
    "ingest",
]
