"""Caso de uso: cambiar la configuración de operación."""

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from atalayacoin.domain.ports.clock import Clock
from atalayacoin.domain.ports.settings_repository import SettingChange, SettingsRepository
from atalayacoin.domain.trading.settings import OperatingSettings


def update_settings(
    repository: SettingsRepository, clock: Clock, values: Mapping[str, Any]
) -> OperatingSettings:
    current = repository.load()
    updated = replace(current, **values)  # aquí se validan los límites

    changes = {
        name: SettingChange(previous, value)
        for name, value in values.items()
        if (previous := getattr(current, name)) != value
    }
    if changes:
        repository.save(changes, clock.now())
    return updated
