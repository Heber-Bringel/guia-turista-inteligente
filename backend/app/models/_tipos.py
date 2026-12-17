"""Tipos de coluna portáveis entre PostgreSQL e SQLite."""

from datetime import datetime, timezone

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

# JSONB no Postgres (indexável), JSON comum no SQLite dos testes.
JSONDocumento = JSON().with_variant(JSONB(), "postgresql")


def agora_utc() -> datetime:
    """Timestamp atual com fuso UTC."""
    return datetime.now(timezone.utc)
