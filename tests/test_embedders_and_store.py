"""The Embedder implementations and the in-memory VectorStore."""

import io
import json
import math

import boto3
import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

from mochkai.knowledge import FakeEmbedder, InMemoryVectorStore, TitanEmbedder, VectorRecord
from mochkai.knowledge.embedders import EmbeddingError


def record(rid: str, source: str, vector: list[float]) -> VectorRecord:
    return VectorRecord(id=rid, vector=vector, text=rid, metadata={"source": source})


def test_fake_embedder_is_deterministic_and_normalized() -> None:
    first = FakeEmbedder().embed("Python and AWS Lambda")
    second = FakeEmbedder().embed("Python and AWS Lambda")

    assert first == second
    assert len(first) == 1024
    assert math.isclose(math.fsum(v * v for v in first), 1.0)


def test_fake_embedder_ranks_shared_words_higher() -> None:
    embedder = FakeEmbedder(dimensions=256)
    store = InMemoryVectorStore(
        [
            record("a", "a.md", embedder.embed("rocket roller skates for coyotes")),
            record("b", "b.md", embedder.embed("weekend strategy games")),
        ]
    )

    assert store.query(embedder.embed("roller skates"), k=1)[0].id == "a"


def test_fake_embedder_handles_empty_text() -> None:
    vector = FakeEmbedder(dimensions=8).embed("")
    assert math.isclose(math.fsum(v * v for v in vector), 1.0)


def stub_titan(response_body: bytes) -> tuple[TitanEmbedder, Stubber]:
    client = boto3.client(  # pyright: ignore[reportUnknownMemberType]
        "bedrock-runtime",
        region_name="us-west-2",
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
    )
    stubber = Stubber(client)
    stubber.add_response(
        "invoke_model",
        {
            "body": StreamingBody(io.BytesIO(response_body), len(response_body)),
            "contentType": "application/json",
        },
        {
            "modelId": "amazon.titan-embed-text-v2:0",
            "body": json.dumps({"inputText": "hello", "dimensions": 1024, "normalize": True}),
            "contentType": "application/json",
            "accept": "application/json",
        },
    )
    return TitanEmbedder(client), stubber


def test_titan_embedder_sends_v2_request_and_returns_the_embedding() -> None:
    embedder, stubber = stub_titan(json.dumps({"embedding": [0.5] * 1024}).encode())

    with stubber:
        vector = embedder.embed("hello")

    assert vector == [0.5] * 1024
    assert embedder.dimensions == 1024
    stubber.assert_no_pending_responses()


@pytest.mark.parametrize(
    "body", [b'{"embedding": [0.1, 0.2]}', b'{"message": "nope"}', b"not json"]
)
def test_titan_embedder_rejects_unexpected_responses(body: bytes) -> None:
    embedder, stubber = stub_titan(body)

    with stubber, pytest.raises(EmbeddingError):
        embedder.embed("hello")


def test_query_ranks_by_cosine_and_limits_to_k() -> None:
    store = InMemoryVectorStore(
        [
            record("x", "x.md", [1.0, 0.0]),
            record("y", "y.md", [0.6, 0.8]),
            record("z", "z.md", [-1.0, 0.0]),
        ]
    )

    results = store.query([2.0, 0.0], k=2)

    assert [r.id for r in results] == ["x", "y"]
    assert math.isclose(results[0].score, 1.0)
    assert math.isclose(results[1].score, 0.6)


def test_delete_by_source_removes_only_that_source() -> None:
    store = InMemoryVectorStore(
        [record("a#0", "a.md", [1.0]), record("a#1", "a.md", [1.0]), record("b#0", "b.md", [1.0])]
    )

    store.delete_by_source("a.md")

    assert [r.id for r in store.records()] == ["b#0"]
    assert store.list_sources() == {"b.md"}


def test_upsert_replaces_by_id() -> None:
    store = InMemoryVectorStore([record("a#0", "a.md", [1.0])])

    store.upsert([VectorRecord(id="a#0", vector=[0.5], text="new", metadata={"source": "a.md"})])

    assert [r.text for r in store.records()] == ["new"]


def test_query_rejects_bad_k_and_mismatched_dimensions() -> None:
    store = InMemoryVectorStore([record("a", "a.md", [1.0, 0.0])])

    with pytest.raises(ValueError, match="k must be positive"):
        store.query([1.0, 0.0], k=0)
    with pytest.raises(ValueError, match="dimensions differ"):
        store.query([1.0, 0.0, 0.0], k=1)


def test_record_requires_a_source() -> None:
    with pytest.raises(ValueError, match="source"):
        VectorRecord(id="a", vector=[1.0], text="t", metadata={})
