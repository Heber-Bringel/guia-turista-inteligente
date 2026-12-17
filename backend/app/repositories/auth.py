"""Repositório de autenticação no banco relacional (usuários e tokens revogados)."""

import uuid
from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import TokenRevogado, Usuario
from app.models._tipos import agora_utc


def obter_ou_criar_usuario_google(
    sessao: Session,
    *,
    google_sub: str,
    email: str | None,
    nome: str,
) -> Usuario:
    """Busca ou cria o usuário autenticado via Google e mantém nome/e-mail atualizados."""
    user_id = f"usr_google_{google_sub}"
    usuario = sessao.get(Usuario, user_id)
    email_limpo = email.strip() if isinstance(email, str) and email.strip() else None

    if usuario is not None:
        usuario.nome = nome
        if email_limpo and email_limpo != usuario.email:
            usuario.email = email_limpo
        usuario.eh_visitante = False
    else:
        usuario = Usuario(
            id=user_id,
            email=email_limpo,
            nome=nome,
            eh_visitante=False,
        )
        sessao.add(usuario)

    sessao.commit()
    sessao.refresh(usuario)
    return usuario


def criar_usuario_visitante(sessao: Session) -> Usuario:
    """Cria e persiste um usuário visitante temporário no banco."""
    user_id = f"visitante_{uuid.uuid4().hex[:12]}"
    usuario = Usuario(
        id=user_id,
        email=None,
        nome="Viajante Visitante",
        eh_visitante=True,
    )
    sessao.add(usuario)
    sessao.commit()
    sessao.refresh(usuario)
    return usuario


def obter_usuario(sessao: Session, usuario_id: str) -> Usuario | None:
    """Retorna o registro do usuário pelo identificador ou None."""
    return sessao.get(Usuario, usuario_id)


def revogar_token(sessao: Session, *, jti: str, expira_em: datetime) -> None:
    """Registra o `jti` do token na tabela de revogação e remove entradas já expiradas."""
    agora = agora_utc()
    dialeto = sessao.get_bind().dialect.name
    insert = pg_insert if dialeto == "postgresql" else sqlite_insert

    sessao.execute(
        insert(TokenRevogado)
        .values(jti=jti, expira_em=expira_em, revogado_em=agora)
        .on_conflict_do_nothing(index_elements=["jti"])
    )
    sessao.execute(delete(TokenRevogado).where(TokenRevogado.expira_em < agora))
    sessao.commit()


def token_revogado(sessao: Session, jti: str) -> bool:
    """Indica se o `jti` informado consta na lista de tokens revogados."""
    return sessao.get(TokenRevogado, jti) is not None
