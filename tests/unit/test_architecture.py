"""Las dependencias apuntan hacia adentro y el dominio no usa librerías externas."""

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

import atalayacoin

PACKAGE = "atalayacoin"
ROOT = Path(atalayacoin.__file__).parent

ALLOWED_LAYERS = {
    "domain": {"domain"},
    "application": {"application", "domain"},
    "infrastructure": {"infrastructure", "application", "domain"},
    "api": {"api", "application", "domain"},
    "ui": {"ui", "application", "domain"},
}
# importlib permitiría cargar una librería externa sin que esta prueba la vea.
STANDARD_LIBRARY = sys.stdlib_module_names - {"importlib"}


def imported_modules(source: str, package: str) -> Iterator[str]:
    """Módulos importados, también dentro de funciones y con rutas relativas."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            parents = package.split(".")[: -(node.level - 1) or None] if node.level else []
            base = ".".join([*parents, *([node.module] if node.module else [])])
            # `from atalayacoin import api` solo nombra la capa en el alias.
            yield from (f"{base}.{alias.name}" for alias in node.names)


def violations(layer: str, source: str, package: str) -> list[str]:
    found = []
    for module in imported_modules(source, package):
        root, *rest = module.split(".")
        if root == PACKAGE:
            allowed = bool(rest) and rest[0] in ALLOWED_LAYERS[layer]
        else:
            allowed = layer != "domain" or root in STANDARD_LIBRARY
        if not allowed:
            found.append(module)
    return found


@pytest.mark.parametrize("layer", ALLOWED_LAYERS)
def test_layer_only_imports_what_it_may(layer: str) -> None:
    files = sorted((ROOT / layer).rglob("*.py"))
    assert files, f"no hay archivos en {layer}: ¿cambió la estructura?"

    found = {
        str(file.relative_to(ROOT)): bad
        for file in files
        if (
            bad := violations(
                layer,
                file.read_text(encoding="utf-8"),
                ".".join([PACKAGE, *file.relative_to(ROOT).parent.parts]),
            )
        )
    }

    assert found == {}


@pytest.mark.parametrize(
    ("layer", "source"),
    [
        ("domain", "import sqlalchemy"),
        ("domain", "from fastapi import FastAPI"),
        ("domain", "def f():\n    import talib"),
        ("domain", "import importlib"),
        ("domain", "from atalayacoin.application.health import check_health"),
        ("domain", "from atalayacoin import infrastructure"),
        ("domain", "from ...infrastructure import config"),
        ("application", "from atalayacoin.infrastructure.config import Settings"),
        ("api", "from atalayacoin.infrastructure.config import Settings"),
        ("ui", "from atalayacoin.api.app import create_app"),
        ("infrastructure", "import atalayacoin.api.app"),
    ],
)
def test_violations_are_detected(layer: str, source: str) -> None:
    assert violations(layer, source, f"{PACKAGE}.{layer}.trading")


@pytest.mark.parametrize(
    ("layer", "source"),
    [
        ("domain", "from decimal import Decimal"),
        ("domain", "from atalayacoin.domain.trading.mode import TradingMode"),
        ("domain", "from .mode import TradingMode"),
        ("domain", "from ..ports import clock"),
        ("application", "from atalayacoin.domain.trading.mode import TradingMode"),
        ("infrastructure", "import sqlalchemy"),
    ],
)
def test_valid_imports_are_accepted(layer: str, source: str) -> None:
    assert violations(layer, source, f"{PACKAGE}.{layer}.trading") == []
