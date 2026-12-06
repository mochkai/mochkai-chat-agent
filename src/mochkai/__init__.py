"""Mochkai: a LangGraph chat agent that answers Visitor questions about its Owner.

The package is split into subpackages that are filled in milestone by milestone
(see ``docs/DESIGN.md`` section 10).
"""

from importlib.metadata import version

__version__: str = version("mochkai")

__all__ = ["__version__"]
