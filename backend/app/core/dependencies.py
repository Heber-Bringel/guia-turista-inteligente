"""Dependências injetáveis do FastAPI (cliente HTTP compartilhado, autenticação JWT, X-Support-Key e Accept-Language)."""

import hmac
from typing import Annotated, Literal

import httpx
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import logger
from app.core.security import (
    ConfiguracaoAuthError,
    TokenExpiradoError,
    TokenInvalidoError,
    decodificar_token_acesso,
)
from app.db.session import get_db
from app.repositories import auth as auth_repo
from app.schemas.auth import UsuarioPerfil

IDIOMAS_SUPORTADOS = {"pt", "en", "es", "fr", "zh", "hi", "ar", "ru"}

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description="Token JWT Bearer emitido pelo backend.",
)


async def obter_http_client(request: Request) -> httpx.AsyncClient:
    """Injeta a instância global de httpx.AsyncClient criada no lifespan da aplicação."""
    client = getattr(request.app.state, "http_client", None)
    if client is None or not isinstance(client, httpx.AsyncClient):
        logger.warning("http_client não encontrado no app.state. Criando cliente temporário.")
        return httpx.AsyncClient(timeout=10.0)
    return client


def normalizar_idioma(accept_language: str | None) -> str:
    """Extrai e normaliza o código de idioma principal do cabeçalho Accept-Language (padrão 'pt').

    Exemplos:
    - 'en-US,en;q=0.9,pt-BR;q=0.8' -> 'en'
    - 'zh-CN' -> 'zh'
    - 'pt-BR' -> 'pt'
    - None ou idioma desconhecido -> 'pt'
    """
    if not accept_language or not isinstance(accept_language, str):
        return "pt"
    primeiro_token = accept_language.split(",")[0].split(";")[0].strip().lower()
    if not primeiro_token:
        return "pt"
    codigo_base = primeiro_token.split("-")[0].split("_")[0].strip()
    return codigo_base if codigo_base in IDIOMAS_SUPORTADOS else "pt"


async def obter_idioma(
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> str:
    """Dependência FastAPI que injeta o idioma normalizado a partir de Accept-Language."""
    return normalizar_idioma(accept_language)


async def validar_support_key(
    x_support_key: Annotated[str | None, Header(alias="X-Support-Key")] = None,
) -> str:
    """Protege endpoints operacionais e de ChatOps exigindo o cabeçalho X-Support-Key.

    Retorna HTTP 401 se o cabeçalho estiver ausente ou HTTP 403 se a chave for inválida.
    """
    chave_recebida = (x_support_key or "").strip()
    if not chave_recebida:
        logger.warning("Acesso bloqueado a endpoint de suporte: cabeçalho X-Support-Key ausente.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Acesso restrito à equipe de suporte: cabeçalho X-Support-Key obrigatório.",
        )

    chave_esperada = (settings.SUPPORT_API_KEY or "").strip()
    if not chave_esperada or not hmac.compare_digest(chave_recebida, chave_esperada):
        logger.warning("Acesso bloqueado a endpoint de suporte: X-Support-Key inválida.")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado: credencial X-Support-Key inválida.",
        )

    return chave_recebida


async def usuario_atual(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> UsuarioPerfil:
    """Valida o JWT Bearer da requisição, verifica revogação no banco e carrega o usuário."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sua sessão expirou ou credenciais ausentes. Entre novamente para continuar.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials.strip()
    try:
        claims = decodificar_token_acesso(token)
    except ConfiguracaoAuthError as exc:
        logger.error("Falha de configuração JWT: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Serviço de autenticação indisponível no momento.",
        ) from exc
    except TokenExpiradoError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expirado. Entre novamente para continuar.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except TokenInvalidoError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido ou adulterado.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if auth_repo.token_revogado(db, claims["jti"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token revogado. Entre novamente para continuar.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    usuario = auth_repo.obter_usuario(db, claims["sub"])
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário da sessão não encontrado.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    modo: Literal["google", "visitante"] = (
        "visitante" if (usuario.eh_visitante or claims["role"] == "visitante") else "google"
    )
    nome_padrao = "Viajante Visitante" if modo == "visitante" else "Viajante Conectado"
    foto_padrao = "/static/img/visitante.svg" if modo == "visitante" else None

    return UsuarioPerfil(
        id=usuario.id,
        nome=usuario.nome or nome_padrao,
        email=usuario.email,
        foto=claims.get("foto") or foto_padrao,
        modo=modo,
        accessToken=token,
        expiresAt=int(claims["exp"] * 1000),
    )


async def usuario_nao_visitante(
    user: Annotated[UsuarioPerfil, Depends(usuario_atual)],
) -> UsuarioPerfil:
    """Restringe rotas de escrita a usuários autenticados via Google (bloqueia visitantes com 403)."""
    if user.modo == "visitante":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Visitantes não possuem permissão para gravar, alterar ou excluir viagens. Faça login com Google.",
        )
    return user
