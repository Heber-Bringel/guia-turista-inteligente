"""Utilitários de segurança: verificação de Google id_token e emissão/validação de JWT próprio (HS256)."""

import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, TypedDict

import jwt
import requests
from google.auth import exceptions as google_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from app.core.config import settings

RoleUsuario = Literal["google", "visitante"]

_EMISSORES_GOOGLE = {"accounts.google.com", "https://accounts.google.com"}


class ConfiguracaoAuthError(RuntimeError):
    """Erro de configuração de autenticação no servidor (ex.: JWT_SECRET ou GOOGLE_CLIENT_ID ausente)."""


class TokenInvalidoError(ValueError):
    """Erro lançado quando o token JWT está ausente, malformado ou adulterado."""


class TokenExpiradoError(TokenInvalidoError):
    """Erro lançado quando o token JWT ou id_token expirou."""


class GoogleAuthIndisponivelError(RuntimeError):
    """Erro de transporte/rede ao verificar o id_token com os servidores do Google."""


class TokenPayload(TypedDict, total=False):
    """Estrutura esperada das claims do JWT emitido pelo backend."""

    sub: str
    role: RoleUsuario
    jti: str
    iat: int
    exp: int
    foto: str | None


def _obter_jwt_secret() -> str:
    """Retorna o segredo HMAC configurado via variável de ambiente ou falha de forma explícita."""
    segredo = (settings.JWT_SECRET or "").strip()
    if not segredo:
        raise ConfiguracaoAuthError("JWT_SECRET não configurado nas variáveis de ambiente.")
    return segredo


def criar_token_acesso(
    *,
    usuario_id: str,
    role: RoleUsuario,
    foto: str | None = None,
    expires_minutes: int | None = None,
) -> tuple[str, str, datetime, int]:
    """Gera um JWT HS256 assinado pelo backend com expiração curta e jti único.

    Retorna `(token, jti, expira_em, expires_in_segundos)`.
    """
    agora = datetime.now(timezone.utc)
    minutos = expires_minutes if expires_minutes is not None else settings.JWT_EXPIRE_MINUTES
    expira_em = agora + timedelta(minutes=minutos)
    jti = uuid.uuid4().hex

    claims: dict[str, Any] = {
        "sub": usuario_id,
        "role": role,
        "jti": jti,
        "iat": int(agora.timestamp()),
        "exp": int(expira_em.timestamp()),
    }
    if foto:
        claims["foto"] = foto

    token = jwt.encode(claims, _obter_jwt_secret(), algorithm=settings.JWT_ALGORITHM)
    return token, jti, expira_em, minutos * 60


def decodificar_token_acesso(token: str) -> TokenPayload:
    """Valida assinatura, expiração e claims obrigatórias do JWT emitido pelo backend."""
    try:
        claims = jwt.decode(
            token,
            _obter_jwt_secret(),
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "jti", "exp", "iat", "role"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiradoError("Token expirado. Entre novamente para continuar.") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenInvalidoError("Token inválido ou adulterado.") from exc

    sub = claims.get("sub")
    jti = claims.get("jti")
    role = claims.get("role")
    exp = claims.get("exp")

    if not isinstance(sub, str) or not sub.strip():
        raise TokenInvalidoError("Token inválido ou adulterado.")
    if not isinstance(jti, str) or not jti.strip():
        raise TokenInvalidoError("Token inválido ou adulterado.")
    if role not in ("google", "visitante"):
        raise TokenInvalidoError("Token inválido ou adulterado.")
    if not isinstance(exp, (int, float)):
        raise TokenInvalidoError("Token inválido ou adulterado.")

    return {
        "sub": sub.strip(),
        "role": role,
        "jti": jti.strip(),
        "iat": int(claims["iat"]),
        "exp": int(exp),
        "foto": claims.get("foto") if isinstance(claims.get("foto"), str) else None,
    }


def verificar_id_token_google(credential: str) -> dict[str, Any]:
    """Verifica criptograficamente o id_token do Google (assinatura, aud, iss e expiração)."""
    client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    if not client_id:
        raise ConfiguracaoAuthError("GOOGLE_CLIENT_ID não configurado no servidor.")

    try:
        claims = google_id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            audience=client_id,
        )
    except (google_exceptions.TransportError, requests.RequestException) as exc:
        raise GoogleAuthIndisponivelError(
            "Não foi possível conectar ao serviço de autenticação do Google."
        ) from exc
    except (google_exceptions.GoogleAuthError, ValueError, TypeError) as exc:
        raise TokenInvalidoError("Token do Google inválido ou expirado.") from exc

    if not isinstance(claims, dict):
        raise TokenInvalidoError("Token do Google inválido ou expirado.")

    iss = claims.get("iss")
    if iss is not None and iss not in _EMISSORES_GOOGLE:
        raise TokenInvalidoError("Emissor do token do Google inválido.")

    if claims.get("aud") != client_id:
        raise TokenInvalidoError("Audience do token não corresponde ao Client ID configurado.")

    sub = str(claims.get("sub") or "").strip()
    if not sub:
        raise TokenInvalidoError("Identificador do usuário ausente no token do Google.")

    if "exp" in claims and int(claims["exp"]) <= int(time.time()):
        raise TokenExpiradoError("Token do Google expirado.")

    return dict(claims)
