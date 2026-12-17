"""Model de usuário (conta Google ou visitante temporário)."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models._tipos import agora_utc

if TYPE_CHECKING:
    from app.models.viagem import Viagem


class Usuario(Base):
    """Dono das viagens. O `id` é o mesmo identificador usado hoje pela API (ex.: `usr_...`, `visitante_...`)."""

    __tablename__ = "usuarios"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    nome: Mapped[str | None] = mapped_column(String(200))
    eh_visitante: Mapped[bool] = mapped_column(default=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora_utc)

    viagens: Mapped[list["Viagem"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )
