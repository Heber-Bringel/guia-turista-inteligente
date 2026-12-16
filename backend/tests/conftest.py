"""Configuração e fixtures compartilhadas do Pytest para o backend FastAPI."""

import os
import sys
from pathlib import Path
from typing import Generator
import httpx
import pytest
from fastapi.testclient import TestClient

# Garante que o diretório 'backend' esteja no sys.path para importação de app.*
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.core.config import settings
from app.core.cache import cache
from app.db.base import Base
from app.db.session import criar_tabelas, obter_engine
from app.main import app


@pytest.fixture(autouse=True)
def isolar_ambiente_teste(tmp_path: Path) -> Generator[None, None, None]:
    """Isola o banco e limpa o cache entre os testes.

    Padrão: um SQLite novo por teste. Com TEST_DATABASE_URL (ex.: Postgres no CI) usa esse banco,
    cria as tabelas e esvazia todas ao fim de cada teste.
    """
    arquivo_teste = tmp_path / "viagens_teste.json"
    caminho_original = settings.DATA_FILE_PATH
    url_original = settings.DATABASE_URL
    url_teste = os.environ.get("TEST_DATABASE_URL")

    settings.DATA_FILE_PATH = str(arquivo_teste)
    settings.DATABASE_URL = url_teste or f"sqlite:///{(tmp_path / 'teste.db').as_posix()}"
    criar_tabelas()
    cache.clear()

    yield

    if url_teste:
        with obter_engine().begin() as conexao:
            for tabela in reversed(Base.metadata.sorted_tables):
                conexao.execute(tabela.delete())
    obter_engine().dispose()
    settings.DATA_FILE_PATH = caminho_original
    settings.DATABASE_URL = url_original
    cache.clear()
    if arquivo_teste.exists():
        try:
            arquivo_teste.unlink()
        except OSError:
            pass


@pytest.fixture(autouse=True)
def bloquear_rede_externa(monkeypatch: pytest.MonkeyPatch) -> None:
    """Impede chamadas reais aos provedores: o transporte de rede do httpx passa a falhar nos testes.

    `httpx.MockTransport` (usado nos testes dos serviços) é outra classe e continua funcionando.
    Serviços não simulados degradam como numa queda do provedor, sem lentidão nem dependência de internet.
    """

    async def _bloqueado(self: httpx.AsyncHTTPTransport, request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Rede externa bloqueada nos testes: simule o serviço ou use MockTransport.", request=request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _bloqueado)


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Cliente de teste do FastAPI gerenciado com o ciclo de vida (lifespan)."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth_headers() -> dict[str, str]:
    """Cabeçalhos com usuário comum autenticado para testes."""
    return {"X-User-Id": "usr_teste_mikaelle"}


@pytest.fixture
def auth_headers_visitante() -> dict[str, str]:
    """Cabeçalhos com usuário visitante temporário para testes."""
    return {"X-User-Id": "visitante_a1b2c3d4e5f6"}


@pytest.fixture
def auth_headers_outro_usuario() -> dict[str, str]:
    """Cabeçalhos de um segundo usuário para testes de isolamento de histórico."""
    return {"X-User-Id": "usr_outro_viajante"}

