"""Ingest the Knowledge Base: ``uv run python scripts/ingest.py --help``.

A thin wrapper around the ``mochkai-ingest`` console script
(:func:`mochkai.knowledge.cli.main`), so ingest can be run as a plain script locally
and in GitHub Actions.
"""

import sys

from mochkai.knowledge.cli import main

if __name__ == "__main__":
    sys.exit(main())
