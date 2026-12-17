"""Lista de tokens JWT revogados no logout (usada pela autenticação da Mikaelle)."""

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models._tipos import agora_utc


class TokenRevogado(Base):
    """Guarda o `jti` de cada token invalidado até ele expirar; depois pode ser apagado."""

    __tablename__ = "tokens_revogados"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revogado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora_utc)
