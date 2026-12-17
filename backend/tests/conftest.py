"""Configuração e fixtures compartilhadas do Pytest para o backend FastAPI."""

import os
import sys
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

# Garante que o diretório 'backend' esteja no sys.path para importação de app.*
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.core.cache import cache
from app.core.config import settings
from app.core.security import RoleUsuario, criar_token_acesso
from app.db.base import Base
from app.db.session import criar_tabelas, nova_sessao, obter_engine
from app.main import app
from app.models import Usuario


def criar_headers_autenticados(
    usuario_id: str,
    *,
    nome: str = "Viajante Teste",
    email: str | None = None,
    eh_visitante: bool = False,
) -> dict[str, str]:
    """Garante o usuário no banco e retorna cabeçalhos Bearer com JWT assinado."""
    with nova_sessao() as sessao:
        if sessao.get(Usuario, usuario_id) is None:
            sessao.add(
                Usuario(
                    id=usuario_id,
                    nome=nome,
                    email=email,
                    eh_visitante=eh_visitante,
                )
            )
            sessao.commit()
    role: RoleUsuario = "visitante" if eh_visitante else "google"
    token, _jti, _expira_em, _expires_in = criar_token_acesso(usuario_id=usuario_id, role=role)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def isolar_ambiente_teste(tmp_path: Path) -> Generator[None, None, None]:
    """Isola o banco, segredos de teste e cache entre os testes.

    Padrão: um SQLite novo por teste. Com TEST_DATABASE_URL (ex.: Postgres no CI) usa esse banco,
    cria as tabelas e esvazia todas ao fim de cada teste.
    """
    arquivo_teste = tmp_path / "viagens_teste.json"
    caminho_original = settings.DATA_FILE_PATH
    url_original = settings.DATABASE_URL
    jwt_secret_original = settings.JWT_SECRET
    jwt_expire_original = settings.JWT_EXPIRE_MINUTES
    support_key_original = settings.SUPPORT_API_KEY
    google_client_id_original = settings.GOOGLE_CLIENT_ID
    url_teste = os.environ.get("TEST_DATABASE_URL")

    settings.DATA_FILE_PATH = str(arquivo_teste)
    settings.DATABASE_URL = url_teste or f"sqlite:///{(tmp_path / 'teste.db').as_posix()}"
    settings.JWT_SECRET = "segredo-jwt-para-testes-automatizados-com-32-bytes"
    settings.JWT_EXPIRE_MINUTES = 30
    settings.SUPPORT_API_KEY = "support-key-apenas-para-testes-u4"
    settings.GOOGLE_CLIENT_ID = "client-id-google-para-testes.apps.googleusercontent.com"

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
    settings.JWT_SECRET = jwt_secret_original
    settings.JWT_EXPIRE_MINUTES = jwt_expire_original
    settings.SUPPORT_API_KEY = support_key_original
    settings.GOOGLE_CLIENT_ID = google_client_id_original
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
        raise httpx.ConnectError(
            "Rede externa bloqueada nos testes: simule o serviço ou use MockTransport.",
            request=request,
        )

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _bloqueado)


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Cliente de teste do FastAPI gerenciado com o ciclo de vida (lifespan)."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def usuario_teste_id() -> str:
    """Identificador padrão do usuário Google principal nos testes."""
    return "usr_teste_mikaelle"


@pytest.fixture
def outro_usuario_teste_id() -> str:
    """Identificador do segundo usuário Google para testes de isolamento."""
    return "usr_outro_viajante"


@pytest.fixture
def visitante_teste_id() -> str:
    """Identificador padrão do usuário visitante nos testes."""
    return "visitante_a1b2c3d4e5f6"


@pytest.fixture
def auth_headers(usuario_teste_id: str) -> dict[str, str]:
    """Cabeçalhos Bearer JWT de usuário Google autenticado para testes."""
    return criar_headers_autenticados(
        usuario_teste_id,
        nome="Mikaelle Teste",
        email="mikaelle.teste@example.com",
    )


@pytest.fixture
def auth_headers_visitante(visitante_teste_id: str) -> dict[str, str]:
    """Cabeçalhos Bearer JWT de usuário visitante temporário para testes."""
    return criar_headers_autenticados(
        visitante_teste_id,
        nome="Viajante Visitante",
        eh_visitante=True,
    )


@pytest.fixture
def auth_headers_outro_usuario(outro_usuario_teste_id: str) -> dict[str, str]:
    """Cabeçalhos Bearer JWT de um segundo usuário para testes de isolamento de histórico."""
    return criar_headers_autenticados(
        outro_usuario_teste_id,
        nome="Outro Viajante",
        email="outro.teste@example.com",
    )
