"""Pacote de componentes essenciais (core) da aplicação FastAPI."""

from typing import Any

from app.core.cache import cache
from app.core.circuit_breaker import CircuitBreaker, CircuitState, obter_circuit_breaker
from app.core.config import settings
from app.core.logging_config import (
    get_correlation_id,
    logger,
    set_correlation_id,
    setup_logging,
)

__all__ = [
    "CircuitBreaker",
    "CircuitState",
    "cache",
    "get_correlation_id",
    "logger",
    "obter_circuit_breaker",
    "obter_http_client",
    "set_correlation_id",
    "settings",
    "setup_logging",
    "usuario_atual",
    "usuario_nao_visitante",
]


def __getattr__(name: str) -> Any:
    """Importa dependências sob demanda para evitar import circular com `app.db.session`."""
    if name in {"obter_http_client", "usuario_atual", "usuario_nao_visitante"}:
        from app.core import dependencies

        return getattr(dependencies, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
