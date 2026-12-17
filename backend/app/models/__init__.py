"""Models ORM da aplicação."""

from app.models.token_revogado import TokenRevogado
from app.models.usuario import Usuario
from app.models.viagem import Viagem

__all__ = ["TokenRevogado", "Usuario", "Viagem"]
