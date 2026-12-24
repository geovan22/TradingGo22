from pathlib import Path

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
