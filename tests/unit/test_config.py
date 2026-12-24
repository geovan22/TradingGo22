from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import make_url

from atalayacoin.domain.trading.mode import TradingMode
from atalayacoin.infrastructure.config import Settings, load_settings

EXAMPLE = Path(__file__).parents[2] / ".env.example"


def test_defaults_are_safe() -> None:
    settings = load_settings()

    assert settings.trading_mode is TradingMode.DEMO
    assert settings.bind_host == "127.0.0.1"


def test_live_without_confirmation_stays_in_demo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRADING_MODE", "live")

    settings = load_settings()

    assert settings.trading_mode is TradingMode.DEMO
    assert settings.mode_decision.warning


def test_live_with_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRADING_MODE", "live")
    monkeypatch.setenv("LIVE_CONFIRMED", "true")

    assert load_settings().trading_mode is TradingMode.LIVE


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("TRADING_MODE", "shadow"),
        ("TRADING_MODE", "liev"),
        ("BIND_HOST", "0.0.0.0"),
        ("BIND_HOST", "192.168.1.10"),
        ("API_TOKEN", "corto"),
        ("API_TOKEN", ""),
        ("DATABASE_URL", "no es una url"),
        ("DATABASE_URL", "postgresql://user:Mi@Clave9@localhost/db"),
        ("DATABASE_URL", "postgresql://user:Mi@Cla:ve9@localhost/db"),
    ],
)
def test_dangerous_values_are_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        load_settings()


def test_errors_never_show_the_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_TOKEN", "clave-corta")

    with pytest.raises(ValidationError) as error:
        load_settings()

    assert "clave-corta" not in str(error.value)


def test_secrets_are_hidden_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_TOKEN", "123:abc")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:p%40ss@host/db")

    settings = load_settings()

    assert settings.secret_values() >= {"123:abc", "p%40ss", "p@ss"}
    for secret in settings.secret_values():
        assert secret not in repr(settings)


@pytest.mark.parametrize(
    "password", ["Mi#Clave9", "Mi/Clave9", "Mi?Clave9", "Mi[Clave9", "Mi%40Cl9"]
)
def test_database_password_is_always_a_known_secret(
    monkeypatch: pytest.MonkeyPatch, password: str
) -> None:
    url = f"postgresql://user:{password}@localhost/db"
    monkeypatch.setenv("DATABASE_URL", url)

    secrets = load_settings().secret_values()

    assert password in secrets
    parsed = make_url(url)
    assert parsed.password in secrets
    rendered = parsed.render_as_string(hide_password=False)
    assert any(secret in rendered for secret in secrets)


def test_reads_env_file_saved_with_notepad(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("API_TOKEN")
    Path(".env").write_text(f"API_TOKEN={'x' * 32}\nBIND_HOST=localhost\n", encoding="utf-8-sig")

    settings = load_settings()

    assert settings.api_token.get_secret_value() == "x" * 32
    assert settings.bind_host == "localhost"


def test_example_file_lists_every_variable() -> None:
    documented = {
        line.split("=")[0]
        for line in EXAMPLE.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    }
    expected = {
        str(field.validation_alias or name).upper() for name, field in Settings.model_fields.items()
    }

    assert documented == expected


def test_example_file_works_with_a_token(monkeypatch: pytest.MonkeyPatch) -> None:
    Path(".env").write_bytes(EXAMPLE.read_bytes())

    assert load_settings().trading_mode is TradingMode.DEMO

    monkeypatch.delenv("API_TOKEN")
    with pytest.raises(ValidationError, match="api_token"):
        load_settings()
