from pathlib import Path

import httpx2
import pytest

from atalayacoin.infrastructure.config import Settings

API_TOKEN = "token-ficticio-solo-para-las-pruebas"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Ninguna prueba lee el .env ni escribe en la base de datos del usuario."""
    for name, field in Settings.model_fields.items():
        monkeypatch.delenv(str(field.validation_alias or name).upper(), raising=False)
    monkeypatch.setenv("API_TOKEN", API_TOKEN)
    monkeypatch.chdir(tmp_path)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ninguna prueba llama a Binance."""

    def refuse(_transport: httpx2.HTTPTransport, request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError(f"las pruebas no usan la red: {request.url.host}")

    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", refuse)
