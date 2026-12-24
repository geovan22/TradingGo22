"""Caso de uso: comprobar que la app y sus dependencias responden."""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass

logger = logging.getLogger(__name__)

type Probe = Callable[[], None]
"""Comprueba una dependencia. Lanza una excepción si no responde."""


@dataclass(frozen=True, slots=True)
class HealthReport:
    components: Mapping[str, bool]

    @property
    def healthy(self) -> bool:
        return all(self.components.values())


def check_health(probes: Mapping[str, Probe]) -> HealthReport:
    return HealthReport({name: _responds(name, probe) for name, probe in probes.items()})


def _responds(name: str, probe: Probe) -> bool:
    try:
        probe()
    except Exception:
        logger.exception("Una dependencia no responde", extra={"component": name})
        return False
    return True
