"""Caso de uso: cambiar la configuración de operación."""

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from atalayacoin.domain.ports.clock import Clock
from atalayacoin.domain.ports.settings_repository import SettingsRepository
from atalayacoin.domain.trading.settings import OperatingSettings


def update_settings(
    repository: SettingsRepository, clock: Clock, values: Mapping[str, Any]
) -> OperatingSettings:
    # `replace` valida los límites. Si uno falla, no se guarda nada.
    return repository.update(lambda current: replace(current, **values), clock.now())
