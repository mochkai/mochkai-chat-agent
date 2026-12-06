"""The Embedder interface, the Titan Text Embeddings v2 embedder and a fake.

An Embedder turns one text into one vector. Ingest uses it for Knowledge Base chunks
and ``search_knowledge`` uses the same model for queries, so both sets of vectors are
comparable.
"""

import hashlib
import json
import math
import re
from typing import TYPE_CHECKING, Protocol

import boto3
from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:  # the stubs are a dev dependency only
    from mypy_boto3_bedrock_runtime import BedrockRuntimeClient

TITAN_V2_MODEL_ID = "amazon.titan-embed-text-v2:0"
TITAN_V2_DIMENSIONS = 1024
DEFAULT_REGION = "us-west-2"

_WORD = re.compile(r"\w+")


class _TitanResponse(BaseModel):
    """The part of a Titan v2 ``invoke_model`` response body that is used."""

    embedding: list[float]


class EmbeddingError(RuntimeError):
    """Raised when an embedding service returns an unusable response."""


class Embedder(Protocol):
    """Turns text into a vector."""

    @property
    def dimensions(self) -> int:
        """Length of every vector this embedder returns."""
        ...

    def embed(self, text: str) -> list[float]:
        """Embed one text.

        Args:
            text: The text to embed.

        Returns:
            A vector of length ``dimensions``.
        """
        ...


class TitanEmbedder:
    """Embeds text with Amazon Titan Text Embeddings v2 on Bedrock.

    Vectors are 1024-dimensional and normalized, so cosine similarity and dot product
    agree.
    """

    def __init__(
        self,
        client: "BedrockRuntimeClient | None" = None,
        *,
        region: str = DEFAULT_REGION,
        model_id: str = TITAN_V2_MODEL_ID,
        dimensions: int = TITAN_V2_DIMENSIONS,
    ) -> None:
        """Create the embedder.

        Args:
            client: A ``bedrock-runtime`` client. When omitted, one is created for
                ``region`` with the default AWS credential chain.
            region: AWS region used when ``client`` is omitted.
            model_id: The Bedrock model id.
            dimensions: Output dimensions (Titan v2 supports 256, 512 and 1024).
        """
        # boto3.client's stub overloads include services whose stubs are not installed,
        # so pyright sees the overload set as partially unknown.
        self._client: BedrockRuntimeClient = client or boto3.client(  # pyright: ignore[reportUnknownMemberType]
            "bedrock-runtime", region_name=region
        )
        self._model_id = model_id
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        """Length of every vector this embedder returns."""
        return self._dimensions

    def embed(self, text: str) -> list[float]:
        """Embed one text with Titan v2.

        Args:
            text: The text to embed.

        Returns:
            The normalized embedding.

        Raises:
            EmbeddingError: If the response has no embedding of the expected length.
        """
        body = json.dumps({"inputText": text, "dimensions": self._dimensions, "normalize": True})
        response = self._client.invoke_model(
            modelId=self._model_id,
            body=body,
            contentType="application/json",
            accept="application/json",
        )
        try:
            payload = _TitanResponse.model_validate_json(response["body"].read())
        except ValidationError as exc:
            raise EmbeddingError(f"{self._model_id} returned an unexpected response") from exc
        if len(payload.embedding) != self._dimensions:
            raise EmbeddingError(
                f"{self._model_id} returned {len(payload.embedding)} dimensions, "
                f"expected {self._dimensions}"
            )
        return payload.embedding


class FakeEmbedder:
    """A deterministic, offline embedder for tests and local runs.

    Each word is hashed into one of ``dimensions`` buckets with a ``+1`` or ``-1``
    sign (the "hashing trick"), and the result is normalized. Texts that share words
    therefore score higher than unrelated texts, which is enough to test retrieval
    without a network call. The output is stable across processes and machines.
    """

    def __init__(self, dimensions: int = TITAN_V2_DIMENSIONS) -> None:
        """Create the fake embedder.

        Args:
            dimensions: Length of the vectors to produce.

        Raises:
            ValueError: If ``dimensions`` is not positive.
        """
        if dimensions <= 0:
            raise ValueError(f"dimensions must be positive, got {dimensions}")
        self._dimensions = dimensions

    @property
    def dimensions(self) -> int:
        """Length of every vector this embedder returns."""
        return self._dimensions

    def embed(self, text: str) -> list[float]:
        """Embed one text deterministically.

        Args:
            text: The text to embed.

        Returns:
            A normalized vector of length ``dimensions``.
        """
        vector = [0.0] * self._dimensions
        # An empty text still hashes to one bucket so the vector is never all zeros.
        words = _WORD.findall(text.lower()) or [""]
        for word in words:
            digest = hashlib.blake2b(word.encode("utf-8"), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "big") % self._dimensions
            vector[bucket] += 1.0 if digest[4] % 2 == 0 else -1.0
        norm = math.sqrt(math.fsum(value * value for value in vector))
        if norm == 0.0:  # every word cancelled out
            vector[0], norm = 1.0, 1.0
        return [value / norm for value in vector]
