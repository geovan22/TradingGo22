"""Lo que la app necesita para arrancar: base de datos, claves y permiso de dinero real.

Viene del entorno o del archivo .env. Todo lo demás se configura en la base de datos: ver
`domain/trading/settings.py`.
"""

from ipaddress import ip_address
from pathlib import Path
from urllib.parse import quote

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import make_url
from sqlalchemy.exc import ArgumentError

from atalayacoin.domain.trading.mode import ModeDecision, TradingMode, resolve_mode


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8-sig",  # el Bloc de notas puede agregar una marca al inicio
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,  # un valor inválido puede ser una clave
    )

    # Es solo lo pedido. El modo que vale es `trading_mode`, que exige la confirmación.
    requested_mode: TradingMode = Field(default=TradingMode.DEMO, validation_alias="TRADING_MODE")
    live_confirmed: bool = False

    binance_demo_key: SecretStr | None = None
    binance_demo_private_key_path: Path | None = None
    binance_live_key: SecretStr | None = None
    binance_live_private_key_path: Path | None = None

    database_url: SecretStr = SecretStr("sqlite:///data/atalayacoin.db")

    telegram_token: SecretStr | None = None

    api_token: SecretStr = Field(min_length=32)
    bind_host: str = "127.0.0.1"

    @field_validator("requested_mode")
    @classmethod
    def _only_demo_or_live(cls, value: TradingMode) -> TradingMode:
        if value not in (TradingMode.DEMO, TradingMode.LIVE):
            raise ValueError("debe ser demo o live")
        return value

    @field_validator("database_url")
    @classmethod
    def _readable_url(cls, value: SecretStr) -> SecretStr:
        try:
            misread = "@" in (make_url(value.get_secret_value()).host or "")
        except (ArgumentError, ValueError):
            misread = True
        if misread:
            raise ValueError(
                "no es una dirección válida. Los símbolos de la contraseña van codificados: "
                "por ejemplo, @ se escribe %40"
            ) from None
        return value

    @field_validator("bind_host")
    @classmethod
    def _only_this_computer(cls, value: str) -> str:
        try:
            loopback = ip_address(value).is_loopback
        except ValueError:
            loopback = value == "localhost"
        if not loopback:
            raise ValueError("hasta la fase 7 la app solo escucha en el propio equipo (127.0.0.1)")
        return value

    @property
    def mode_decision(self) -> ModeDecision:
        return resolve_mode(
            live_requested=self.requested_mode is TradingMode.LIVE,
            live_confirmed=self.live_confirmed,
        )

    @property
    def trading_mode(self) -> TradingMode:
        return self.mode_decision.mode

    def secret_values(self) -> frozenset[str]:
        """Valores que nunca deben aparecer en un log."""
        secrets = {
            value.get_secret_value()
            for name in type(self).model_fields
            if name != "database_url" and isinstance(value := getattr(self, name), SecretStr)
        }
        # De la base de datos solo es secreta la contraseña: tal como se escribió, decodificada
        # y como la muestra SQLAlchemy.
        url = self.database_url.get_secret_value()
        if password := make_url(url).password:
            written = url.partition("://")[2].partition("@")[0].partition(":")[2]
            secrets |= {written, password, quote(password, safe=" +")}
        return frozenset(secrets)


def load_settings() -> Settings:
    return Settings()
