import json
import logging
import sys
from decimal import Decimal
from typing import Any

import pytest

from atalayacoin.infrastructure.structured_logging import JsonFormatter

SECRET = "s3cr3t0"


class Unprintable:
    def __str__(self) -> str:
        raise RuntimeError("no se puede mostrar")


def emit(message: str, *args: object, **extra: object) -> dict[str, Any]:
    record = logging.getLogger("test").makeRecord(
        "test", logging.INFO, __file__, 1, message, args, None, extra=extra
    )
    line = JsonFormatter([SECRET]).format(record)
    assert "\n" not in line
    entry: dict[str, Any] = json.loads(line)
    return entry


def test_entry_has_utc_time_and_extra_fields() -> None:
    entry = emit("Orden %s", "enviada", symbol="BTCUSDT", price=Decimal("0.10"))

    assert entry["message"] == "Orden enviada"
    assert entry["level"] == "INFO"
    assert entry["time"].endswith("+00:00")
    assert entry["symbol"] == "BTCUSDT"
    assert entry["price"] == "0.10"


@pytest.mark.parametrize(
    ("message", "args", "extra"),
    [
        (f"clave {SECRET}", (), {}),
        ("clave %s", (SECRET,), {}),
        ("x", (), {"url": f"https://api.telegram.org/bot{SECRET}/getMe"}),
        ("x", (), {"data": {"nested": [f"a{SECRET}b"]}}),
        ("x", (), {"data": {SECRET: 1}}),
        ("x", (), {"error": ValueError(SECRET)}),
        ("sobran %s", (SECRET, SECRET), {}),
        (f"%d {SECRET}", (float("inf"),), {}),
        ("%d %s", (float("inf"), SECRET), {}),
        ("%s %s", (Unprintable(), SECRET), {}),
        (SECRET, (), {"data": Unprintable()}),
    ],
)
def test_known_secrets_never_appear(
    message: str, args: tuple[object, ...], extra: dict[str, object]
) -> None:
    assert SECRET not in json.dumps(emit(message, *args, **extra))


@pytest.mark.parametrize(
    "name", ["api_token", "Authorization", "X-MBX-APIKEY", "password", "signature", "private_key"]
)
def test_sensitive_names_are_hidden(name: str) -> None:
    assert emit("x", data={name: "valor"})["data"] == {name: "***"}


@pytest.mark.parametrize(
    "text", ["Bearer abc123", "GET /api?symbol=X&signature=abc123", "password=abc123"]
)
def test_unknown_credentials_in_text_are_hidden(text: str) -> None:
    assert "abc123" not in emit(text)["message"]


def test_exceptions_are_logged_without_secrets() -> None:
    try:
        raise ConnectionError(f"falló con {SECRET}")
    except ConnectionError:
        record = logging.getLogger("test").makeRecord(
            "test", logging.ERROR, __file__, 1, "Error", (), sys.exc_info()
        )
    entry = json.loads(JsonFormatter([SECRET]).format(record))

    assert "ConnectionError" in entry["exception"]
    assert SECRET not in entry["exception"]


def test_an_event_that_cannot_be_formatted_is_not_lost() -> None:
    entry = emit("Precio %d", float("inf"))

    assert entry["message"] == "Precio %d"
    assert entry["log_error"]


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_values_that_json_does_not_support(value: float) -> None:
    assert emit("x", rsi=value)["rsi"] == str(value)


def test_a_common_word_as_secret_does_not_hide_the_basic_fields() -> None:
    record = logging.makeLogRecord({"name": "atalayacoin.main", "msg": "x", "levelname": "INFO"})

    entry = json.loads(JsonFormatter(["atalayacoin", "INFO"]).format(record))

    assert (entry["logger"], entry["level"]) == ("atalayacoin.main", "INFO")


def test_extra_fields_cannot_replace_the_basic_ones() -> None:
    assert emit("x", level="FALSO")["level"] == "INFO"
