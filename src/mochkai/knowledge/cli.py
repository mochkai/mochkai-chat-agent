"""Command-line entry point for Knowledge Base ingest (``mochkai-ingest``).

Until the S3 Vectors store exists (a later ticket), ingest writes to an in-memory
store, which makes every run a dry run: it validates, chunks and embeds the Knowledge
Base and reports what it would store. Use ``--embedder fake`` (the default, offline) or
``--embedder titan`` (real Bedrock calls in ``us-west-2``).
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

from mochkai.knowledge.chunking import DEFAULT_MAX_TOKENS
from mochkai.knowledge.embedders import (
    DEFAULT_REGION,
    Embedder,
    EmbeddingError,
    FakeEmbedder,
    TitanEmbedder,
)
from mochkai.knowledge.ingest import IngestReport, ingest
from mochkai.knowledge.loader import KnowledgeBaseError
from mochkai.knowledge.vector_store import InMemoryVectorStore

EXIT_OK = 0
EXIT_FAILED = 1
MIN_MAX_TOKENS = 100


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for ``mochkai-ingest``.

    Returns:
        The configured parser.
    """
    parser = argparse.ArgumentParser(
        prog="mochkai-ingest",
        description=(
            "Validate, chunk and embed the Knowledge Base into a VectorStore. "
            "The store is in-memory for now, so this reports what would be stored."
        ),
    )
    parser.add_argument(
        "--kb",
        type=Path,
        default=Path("knowledge"),
        help="Knowledge Base folder (default: ./knowledge)",
    )
    parser.add_argument(
        "--embedder",
        choices=["fake", "titan"],
        default="fake",
        help="fake: deterministic and offline (default); titan: Titan v2 on Bedrock",
    )
    parser.add_argument(
        "--region",
        default=DEFAULT_REGION,
        help=f"AWS region for the Titan embedder (default: {DEFAULT_REGION})",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=DEFAULT_MAX_TOKENS,
        help=f"approximate maximum tokens per chunk (default: {DEFAULT_MAX_TOKENS})",
    )
    parser.add_argument(
        "--show-chunks", action="store_true", help="list every chunk id, heading and size"
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="log progress")
    return parser


def make_embedder(name: str, region: str) -> Embedder:
    """Create the embedder selected on the command line.

    Args:
        name: ``"fake"`` or ``"titan"``.
        region: AWS region for the Titan embedder.

    Returns:
        The embedder.

    Raises:
        ValueError: If ``name`` is not a known embedder.
    """
    if name == "fake":
        return FakeEmbedder()
    if name == "titan":
        return TitanEmbedder(region=region)
    raise ValueError(f"unknown embedder {name!r}")


def format_report(report: IngestReport, *, show_chunks: bool) -> str:
    """Render an ingest report for the terminal.

    Args:
        report: The ingest result.
        show_chunks: Whether to list every chunk under its source.

    Returns:
        The report text.
    """
    lines: list[str] = []
    for source in report.sources:
        lines.append(f"{source.source} [{source.content_type}]: {len(source.chunks)} chunk(s)")
        if show_chunks:
            lines.extend(
                f"  {chunk.id}  ~{chunk.tokens} tokens  {chunk.heading or '(no heading)'}"
                for chunk in source.chunks
            )
    lines.extend(f"removed stale source {source}" for source in report.removed_sources)
    lines.append(f"{report.record_count} record(s) from {len(report.sources)} source(s)")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Run Knowledge Base ingest from the command line.

    Args:
        argv: Arguments without the program name; defaults to ``sys.argv[1:]``.

    Returns:
        ``0`` on success, ``1`` if the Knowledge Base is invalid or embedding failed.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_tokens < MIN_MAX_TOKENS:
        parser.error(f"--max-tokens must be at least {MIN_MAX_TOKENS}")
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)
    try:
        embedder = make_embedder(args.embedder, args.region)
        report = ingest(args.kb, embedder, InMemoryVectorStore(), max_tokens=args.max_tokens)
    except KnowledgeBaseError as exc:
        print(f"ingest failed: {exc}", file=sys.stderr)
        return EXIT_FAILED
    except (EmbeddingError, BotoCoreError, ClientError) as exc:
        print(f"ingest failed: embedding error: {exc}", file=sys.stderr)
        return EXIT_FAILED
    print(format_report(report, show_chunks=args.show_chunks))
    print("(in-memory store: nothing was persisted)")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
