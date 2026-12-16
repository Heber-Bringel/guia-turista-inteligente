"""Model de viagem/roteiro salvo por um usuário."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._tipos import JSONDocumento, agora_utc

if TYPE_CHECKING:
    from app.models.usuario import Usuario


class Viagem(Base):
    """Roteiro gerado. O documento completo (paradas, atrativos, custos...) fica em `dados` (JSONB).

    `pk` é sequencial: listar por `pk` decrescente devolve as mais recentes primeiro, como no JSON antigo.
    `roteiro_id` é o id público usado pela API e é único por usuário.
    """

    __tablename__ = "viagens"
    __table_args__ = (UniqueConstraint("usuario_id", "roteiro_id", name="uq_viagens_usuario_roteiro"),)

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    roteiro_id: Mapped[str] = mapped_column(String(128))
    usuario_id: Mapped[str] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), index=True
    )
    origem: Mapped[str | None] = mapped_column(String(200))
    destino: Mapped[str | None] = mapped_column(String(200))
    dados: Mapped[dict[str, Any]] = mapped_column(JSONDocumento)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora_utc)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora_utc, onupdate=agora_utc
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="viagens")
