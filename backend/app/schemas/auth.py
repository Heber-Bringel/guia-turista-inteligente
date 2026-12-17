"""Esquemas Pydantic v2 estritos para autenticação e perfis de usuário (entrada vs saída)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# =============================================================================
# Schemas de Entrada (Create)
# =============================================================================


class TokenGoogleRequest(BaseModel):
    """Payload recebido para autenticação via Google OAuth."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "credential": "eyJhbGciOiJSUzI1NiIsImtpZCI6IjEyMzQ1NiJ9.exemplo_token_google..."
            }
        },
    )

    credential: str = Field(
        ...,
        min_length=10,
        description="JWT do Google Identity Services emitido no frontend.",
    )


# =============================================================================
# Schemas de Saída (Read) — com from_attributes=True
# =============================================================================


class UsuarioRead(BaseModel):
    """Representação de leitura do usuário persistido no banco de dados."""

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "usr_google_1029384756",
                "nome": "Mikaelle Barroso",
                "email": "mikaelle@example.com",
                "eh_visitante": False,
                "criado_em": "2026-12-16T21:00:00Z",
            }
        },
    )

    id: str = Field(..., description="Identificador único (ID Google ou visitante_uuid).")
    nome: str | None = Field(default=None, description="Nome do usuário.")
    email: str | None = Field(default=None, description="E-mail do usuário.")
    eh_visitante: bool = Field(default=False, description="Indica se a conta é de visitante.")
    criado_em: datetime | None = Field(default=None, description="Data de criação no banco.")


class UsuarioPerfil(BaseModel):
    """Representação padronizada do usuário na sessão ativa."""

    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
        json_schema_extra={
            "example": {
                "id": "usr_google_1029384756",
                "nome": "Mikaelle Barroso",
                "email": "mikaelle@example.com",
                "foto": "https://lh3.googleusercontent.com/a/default-user",
                "modo": "google",
                "accessToken": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "expiresAt": 1793280000000,
            }
        },
    )

    id: str = Field(..., description="Identificador único (ID Google ou visitante_uuid).")
    nome: str = Field(..., description="Nome do usuário ou 'Viajante Visitante'.")
    email: str | None = Field(default=None, description="E-mail do usuário (opcional em visitantes).")
    foto: str | None = Field(default=None, description="URL da foto de perfil.")
    modo: Literal["google", "visitante"] = Field(
        ..., description="Modo de acesso: 'google' ou 'visitante'."
    )
    accessToken: str | None = Field(
        default=None, description="Token JWT de acesso emitido pelo backend."
    )
    expiresAt: int | None = Field(
        default=None, description="Timestamp Unix em milissegundos para expiração da sessão."
    )


class LoginResponse(BaseModel):
    """Resposta estruturada enviada ao frontend após login com sucesso."""

    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
        json_schema_extra={
            "example": {
                "usuario": {
                    "id": "visitante_7f8a9b1c2d3e",
                    "nome": "Viajante Visitante",
                    "email": None,
                    "foto": "/static/img/visitante.svg",
                    "modo": "visitante",
                    "accessToken": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                    "expiresAt": 1793280000000,
                },
                "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "token_type": "bearer",
                "expires_in": 1800,
            }
        },
    )

    usuario: UsuarioPerfil
    access_token: str = Field(..., description="Token JWT bearer assinado pelo backend.")
    token_type: Literal["bearer"] = Field(default="bearer", description="Tipo do token.")
    expires_in: int = Field(default=1800, description="Duração em segundos da sessão.")


class LogoutResponse(BaseModel):
    """Resposta de encerramento de sessão após revogação do token."""

    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
        json_schema_extra={"example": {"mensagem": "Sessão encerrada com sucesso."}},
    )

    mensagem: str = Field(..., description="Confirmação do encerramento da sessão.")
