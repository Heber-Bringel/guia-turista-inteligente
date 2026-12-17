"""Engine, fábrica de sessões e dependência FastAPI `get_db`."""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

_engine: Engine | None = None
_engine_url: str | None = None
SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def normalizar_url(url: str) -> str:
    """Converte URLs `postgres://` / `postgresql://` (comuns em painéis de nuvem) para o driver psycopg 3."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def obter_engine() -> Engine:
    """Retorna o engine da URL atual de `settings.DATABASE_URL`, recriando-o se a URL mudar (útil nos testes)."""
    global _engine, _engine_url
    url = normalizar_url(settings.DATABASE_URL)
    if _engine is None or url != _engine_url:
        if _engine is not None:
            _engine.dispose()
        if url.startswith("sqlite"):
            _engine = create_engine(url, connect_args={"check_same_thread": False})

            @event.listens_for(_engine, "connect")
            def _ativar_fk_sqlite(conexao, _registro):  # type: ignore[no-untyped-def]
                conexao.execute("PRAGMA foreign_keys=ON")
        else:
            _engine = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)
        _engine_url = url
        SessionLocal.configure(bind=_engine)
    return _engine


def eh_sqlite() -> bool:
    """Indica se o banco atual é SQLite (desenvolvimento local e testes rápidos)."""
    return obter_engine().dialect.name == "sqlite"


def nova_sessao() -> Session:
    """Abre uma sessão ligada ao engine atual."""
    obter_engine()
    return SessionLocal()


def get_db() -> Generator[Session, None, None]:
    """Dependência FastAPI: uma sessão por requisição, sempre fechada no fim."""
    sessao = nova_sessao()
    try:
        yield sessao
    finally:
        sessao.close()


def criar_tabelas() -> None:
    """Cria as tabelas direto pelos models. Usado em SQLite local e nos testes; no Postgres use `alembic upgrade head`."""
    import app.models  # noqa: F401  (registra os models no metadata)
    from app.db.base import Base

    Base.metadata.create_all(obter_engine())


def banco_disponivel() -> bool:
    """Executa `SELECT 1` para o readiness probe."""
    try:
        with obter_engine().connect() as conexao:
            conexao.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001  (qualquer falha de conexão = não pronto)
        return False
