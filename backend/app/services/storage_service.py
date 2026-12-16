"""Serviço de persistência das viagens, agora sobre PostgreSQL (SQLAlchemy).

Mantém as mesmas funções públicas da versão em JSON, então as rotas não mudam.
Cada chamada abre sua própria sessão; as versões assíncronas rodam em thread para não bloquear o event loop.
"""

import asyncio
import threading
from collections.abc import Callable
from typing import Any, TypeVar

from app.db.session import eh_sqlite, nova_sessao
from app.repositories import viagens as repo

T = TypeVar("T")

# O SQLite (testes e uso local) aceita um escritor por vez; no Postgres as transações cuidam da concorrência.
_lock_sqlite = threading.RLock()


def _executar(operacao: Callable[..., T], *args: Any) -> T:
    """Abre uma sessão, executa a operação do repositório e garante rollback/fechamento."""
    def rodar() -> T:
        with nova_sessao() as sessao:
            try:
                return operacao(sessao, *args)
            except Exception:
                sessao.rollback()
                raise

    if eh_sqlite():
        with _lock_sqlite:
            return rodar()
    return rodar()


def salvar_nova_viagem_sync(user_id: str, viagem: dict[str, Any]) -> dict[str, Any]:
    """Adiciona (ou substitui, se o id já existir) uma viagem do usuário."""
    return _executar(repo.salvar, user_id, viagem)


def listar_viagens_usuario_sync(user_id: str) -> list[dict[str, Any]]:
    """Lista só as viagens do usuário, mais recentes primeiro."""
    return _executar(repo.listar, user_id)


def obter_viagem_usuario_sync(user_id: str, roteiro_id: str) -> dict[str, Any] | None:
    """Busca uma viagem do usuário pelo id."""
    return _executar(repo.obter, user_id, roteiro_id)


def deletar_viagem_usuario_sync(user_id: str, roteiro_id: str) -> bool:
    """Apaga uma viagem do usuário. True se apagou."""
    return _executar(repo.deletar, user_id, roteiro_id)


def marcar_atrativo_visitado_sync(
    user_id: str, roteiro_id: str, atrativo_id: str, visitado: bool
) -> dict[str, Any] | None:
    """Atualiza o status de visita de um atrativo ou parada."""
    return _executar(repo.marcar_visitado, user_id, roteiro_id, atrativo_id, visitado)


async def salvar_nova_viagem(user_id: str, viagem: dict[str, Any]) -> dict[str, Any]:
    """Versão assíncrona de `salvar_nova_viagem_sync`."""
    return await asyncio.to_thread(salvar_nova_viagem_sync, user_id, viagem)


async def listar_viagens_usuario(user_id: str) -> list[dict[str, Any]]:
    """Versão assíncrona de `listar_viagens_usuario_sync`."""
    return await asyncio.to_thread(listar_viagens_usuario_sync, user_id)


async def obter_viagem_usuario(user_id: str, roteiro_id: str) -> dict[str, Any] | None:
    """Versão assíncrona de `obter_viagem_usuario_sync`."""
    return await asyncio.to_thread(obter_viagem_usuario_sync, user_id, roteiro_id)


async def deletar_viagem_usuario(user_id: str, roteiro_id: str) -> bool:
    """Versão assíncrona de `deletar_viagem_usuario_sync`."""
    return await asyncio.to_thread(deletar_viagem_usuario_sync, user_id, roteiro_id)


async def marcar_atrativo_visitado(
    user_id: str, roteiro_id: str, atrativo_id: str, visitado: bool
) -> dict[str, Any] | None:
    """Versão assíncrona de `marcar_atrativo_visitado_sync`."""
    return await asyncio.to_thread(
        marcar_atrativo_visitado_sync, user_id, roteiro_id, atrativo_id, visitado
    )
