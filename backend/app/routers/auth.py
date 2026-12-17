"""Rotas de autenticação: Google OAuth (verificação de id_token), visitante com JWT restrito e logout."""

import asyncio
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.core.config import settings
from app.core.dependencies import bearer_scheme, usuario_atual
from app.core.logging_config import logger
from app.core.openapi import respostas
from app.core.security import (
    ConfiguracaoAuthError,
    GoogleAuthIndisponivelError,
    TokenInvalidoError,
    criar_token_acesso,
    decodificar_token_acesso,
    verificar_id_token_google,
)
from app.db.session import get_db
from app.repositories import auth as auth_repo
from app.schemas.auth import (
    LoginResponse,
    LogoutResponse,
    TokenGoogleRequest,
    UsuarioPerfil,
    UsuarioRead,
)

router = APIRouter(prefix="/auth", tags=["Autenticação"])


@router.post(
    "/google",
    response_model=LoginResponse,
    summary="Login com Google Identity Services",
    description="Verifica o id_token emitido pelo Google no backend e emite um JWT próprio (HS256).",
    responses=respostas(401, 503),
)
async def login_google(
    payload: TokenGoogleRequest,
    db: Annotated[Session, Depends(get_db)],
) -> LoginResponse:
    """Valida assinatura, audience e expiração do id_token Google e emite JWT assinado pelo backend."""
    try:
        dados_token = await asyncio.to_thread(verificar_id_token_google, payload.credential)
    except (GoogleAuthIndisponivelError, ConfiguracaoAuthError) as exc:
        logger.error("Falha ao verificar id_token do Google: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Não foi possível conectar ao serviço de autenticação do Google.",
        ) from exc
    except TokenInvalidoError as exc:
        logger.warning("id_token do Google rejeitado: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    sub = str(dados_token.get("sub", "")).strip()
    nome = str(dados_token.get("name") or dados_token.get("given_name") or "Viajante Google")
    email = dados_token.get("email") if isinstance(dados_token.get("email"), str) else None
    foto = dados_token.get("picture") if isinstance(dados_token.get("picture"), str) else None

    usuario = auth_repo.obter_ou_criar_usuario_google(
        db,
        google_sub=sub,
        email=email,
        nome=nome,
    )

    token, _jti, expira_em, expires_in = criar_token_acesso(
        usuario_id=usuario.id,
        role="google",
        foto=foto,
    )

    perfil = UsuarioPerfil(
        id=usuario.id,
        nome=usuario.nome or nome,
        email=usuario.email,
        foto=foto,
        modo="google",
        accessToken=token,
        expiresAt=int(expira_em.timestamp() * 1000),
    )

    return LoginResponse(
        usuario=perfil,
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
    )


@router.post(
    "/visitante",
    response_model=LoginResponse,
    summary="Login temporário como visitante",
    description="Cria um usuário visitante no banco e emite JWT com papel restrito (somente leitura).",
)
async def login_visitante(
    db: Annotated[Session, Depends(get_db)],
) -> LoginResponse:
    """Cria uma sessão de visitante isolada com JWT de papel restrito."""
    usuario = auth_repo.criar_usuario_visitante(db)
    # A sessão do visitante dura VISITANTE_TTL_SEGUNDOS (2 h), como a tela de login promete.
    token, _jti, expira_em, expires_in = criar_token_acesso(
        usuario_id=usuario.id,
        role="visitante",
        expires_minutes=max(1, settings.VISITANTE_TTL_SEGUNDOS // 60),
    )

    perfil = UsuarioPerfil(
        id=usuario.id,
        nome=usuario.nome or "Viajante Visitante",
        email=None,
        foto=None,
        modo="visitante",
        accessToken=token,
        expiresAt=int(expira_em.timestamp() * 1000),
    )

    return LoginResponse(
        usuario=perfil,
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
    )


@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
    summary="Encerramento de sessão e revogação do JWT",
    description="Revoga o JWT atual na tabela tokens_revogados para impedir reutilização.",
    responses=respostas(401),
)
async def logout(
    user: Annotated[UsuarioPerfil, Depends(usuario_atual)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> LogoutResponse:
    """Invalida o token JWT atual gravando seu jti na tabela de tokens revogados."""
    if credentials is not None and credentials.credentials.strip():
        claims = decodificar_token_acesso(credentials.credentials.strip())
        expira_em = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)
        auth_repo.revogar_token(db, jti=claims["jti"], expira_em=expira_em)

    cache.delete(f"sessao:{user.id}")
    logger.info("Sessão finalizada e token revogado para o usuário: %s", user.id)
    return LogoutResponse(mensagem="Sessão encerrada com sucesso.")


@router.get(
    "/me",
    response_model=UsuarioRead,
    summary="Dados do usuário autenticado",
    description="Retorna os dados persistidos do usuário dono do JWT Bearer atual.",
    responses=respostas(401, 404),
)
async def obter_perfil_atual(
    user: Annotated[UsuarioPerfil, Depends(usuario_atual)],
    db: Annotated[Session, Depends(get_db)],
) -> UsuarioRead:
    """Lê o usuário autenticado diretamente do banco de dados."""
    usuario = auth_repo.obter_usuario(db, user.id)
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado.",
        )
    return UsuarioRead.model_validate(usuario)
