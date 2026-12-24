"""Logs en JSON, una línea por evento, sin claves."""

import json
import logging
import re
import sys
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from io import TextIOWrapper
from math import isfinite

HIDDEN = "***"

_RESERVED = frozenset(logging.makeLogRecord({}).__dict__) | {
    "asctime",
    "color_message",  # lo agrega uvicorn y repite el mensaje
    *("time", "level", "logger", "message", "exception", "stack"),
}
_SENSITIVE_NAME = re.compile(
    r"token|secret|passw|authorization|signature|cookie|credential|(^|[_-])key$|api_?key",
    re.IGNORECASE,
)
_SENSITIVE_TEXT = re.compile(
    r"\b(bearer\s+|(?:signature|token|secret|password|api_?key)=)[^\s&\"',]+",
    re.IGNORECASE,
)


class JsonFormatter(logging.Formatter):
    def __init__(self, secrets: Iterable[str] = ()) -> None:
        super().__init__()
        # Primero los más largos: uno corto puede ser parte de otro.
        self._secrets = sorted({s for s in secrets if s}, key=len, reverse=True)

    def format(self, record: logging.LogRecord) -> str:
        basic: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
        }
        try:
            return json.dumps(basic | self._details(record), ensure_ascii=False)
        except Exception:
            # Si el error sale de aquí, logging escribe los argumentos sin filtrar en la salida
            # de error y el evento se pierde.
            message = self._hide(record.msg) if isinstance(record.msg, str) else ""
            return json.dumps(
                basic | {"message": message, "log_error": "no se pudo dar formato al evento"},
                ensure_ascii=False,
            )

    def _details(self, record: logging.LogRecord) -> dict[str, object]:
        details: dict[str, object] = {"message": self._clean(record.getMessage())}
        for name, value in record.__dict__.items():
            if name not in _RESERVED:
                details[name] = HIDDEN if _SENSITIVE_NAME.search(name) else self._clean(value)
        if record.exc_info:
            details["exception"] = self._clean(self.formatException(record.exc_info))
        if record.stack_info:
            details["stack"] = self._clean(record.stack_info)
        return details

    def _clean(self, value: object) -> object:
        if value is None or isinstance(value, bool | int):
            return value
        if isinstance(value, float):
            return value if isfinite(value) else str(value)  # JSON no admite NaN ni infinito
        if isinstance(value, Mapping):
            return {
                self._hide(str(name)): HIDDEN
                if _SENSITIVE_NAME.search(str(name))
                else self._clean(item)
                for name, item in value.items()
            }
        if isinstance(value, list | tuple | set | frozenset):
            return [self._clean(item) for item in value]
        return self._hide(str(value))

    def _hide(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, HIDDEN)
        return _SENSITIVE_TEXT.sub(rf"\1{HIDDEN}", text)


def configure_logging(secrets: Iterable[str]) -> None:
    if isinstance(sys.stdout, TextIOWrapper):
        # En Windows, al redirigir a un archivo, la salida no es UTF-8.
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(secrets))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    logging.captureWarnings(True)
    # Anota la dirección completa de cada petición, que en las órdenes incluye la firma.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
