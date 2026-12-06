import importlib

import pytest

import mochkai

SUBPACKAGES = ["graph", "tools", "knowledge", "fallback", "api"]


def test_version_is_non_empty_string() -> None:
    assert isinstance(mochkai.__version__, str)
    assert mochkai.__version__


@pytest.mark.parametrize("name", SUBPACKAGES)
def test_subpackage_is_importable(name: str) -> None:
    module = importlib.import_module(f"mochkai.{name}")
    assert module.__doc__
