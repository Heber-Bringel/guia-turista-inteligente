"""Testes da persistência em banco: repositório, isolamento, migrations e importação do JSON legado."""

import json
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import inspect, select
from sqlalchemy.exc import StatementError

from alembic import command
from app.core.config import settings
from app.db.session import normalizar_url, nova_sessao, obter_engine
from app.models import Usuario, Viagem
from app.repositories import viagens as repo
from app.services import storage_service as storage
from scripts.importar_viagens_json import importar

BACKEND = Path(__file__).resolve().parent.parent


def _viagem(rid: str, **extra: object) -> dict[str, object]:
    return {
        "id": rid,
        "origem": {"cidade": "Teresina", "uf": "PI"},
        "destino": {"cidade": "Brasília", "uf": "DF"},
        "atrativos": [{"id": "a1", "nome": "Catedral", "visitado": False}],
        "paradas": [{"id": "p1", "visitado": False}],
        **extra,
    }


def test_salvar_cria_usuario_e_preenche_colunas() -> None:
    storage.salvar_nova_viagem_sync("usr_douglas", _viagem("r1"))
    with nova_sessao() as s:
        usuario = s.get(Usuario, "usr_douglas")
        linha = s.scalars(select(Viagem)).one()
    assert usuario is not None and usuario.eh_visitante is False
    assert (linha.origem, linha.destino) == ("Teresina/PI", "Brasília/DF")
    assert linha.dados["atrativos"][0]["nome"] == "Catedral"


def test_visitante_marcado() -> None:
    storage.salvar_nova_viagem_sync("visitante_abc", _viagem("r1"))
    with nova_sessao() as s:
        assert s.get(Usuario, "visitante_abc").eh_visitante is True  # type: ignore[union-attr]


def test_listagem_mais_recente_primeiro_e_reenvio_nao_duplica() -> None:
    for rid in ("r1", "r2", "r3"):
        storage.salvar_nova_viagem_sync("u", _viagem(rid))
    storage.salvar_nova_viagem_sync("u", _viagem("r1", titulo="editado"))
    viagens = storage.listar_viagens_usuario_sync("u")
    assert [v["id"] for v in viagens] == ["r1", "r3", "r2"]
    assert viagens[0]["titulo"] == "editado"


def test_isolamento_entre_usuarios() -> None:
    storage.salvar_nova_viagem_sync("a", _viagem("mesmo_id"))
    storage.salvar_nova_viagem_sync("b", _viagem("mesmo_id", dono="b"))
    assert storage.obter_viagem_usuario_sync("c", "mesmo_id") is None
    assert storage.deletar_viagem_usuario_sync("c", "mesmo_id") is False
    assert storage.obter_viagem_usuario_sync("b", "mesmo_id")["dono"] == "b"  # type: ignore[index]
    assert storage.deletar_viagem_usuario_sync("a", "mesmo_id") is True
    assert storage.listar_viagens_usuario_sync("a") == []
    assert len(storage.listar_viagens_usuario_sync("b")) == 1


def test_marcar_visitado_persiste() -> None:
    storage.salvar_nova_viagem_sync("u", _viagem("r1"))
    retorno = storage.marcar_atrativo_visitado_sync("u", "r1", "a1", True)
    assert retorno["atrativos"][0]["visitado"] is True  # type: ignore[index]
    salvo = storage.obter_viagem_usuario_sync("u", "r1")
    assert salvo["atrativos"][0]["visitado"] is True  # type: ignore[index]
    assert salvo["paradas"][0]["visitado"] is False  # type: ignore[index]
    assert storage.marcar_atrativo_visitado_sync("outro", "r1", "a1", True) is None


def test_documento_devolvido_e_copia() -> None:
    """Alterar o dict devolvido não altera o banco sem uma gravação explícita."""
    storage.salvar_nova_viagem_sync("u", _viagem("r1"))
    obtido = storage.obter_viagem_usuario_sync("u", "r1")
    obtido["atrativos"][0]["visitado"] = True  # type: ignore[index]
    assert storage.obter_viagem_usuario_sync("u", "r1")["atrativos"][0]["visitado"] is False  # type: ignore[index]


def test_apagar_usuario_apaga_viagens_em_cascata() -> None:
    storage.salvar_nova_viagem_sync("u", _viagem("r1"))
    with nova_sessao() as s:
        s.delete(s.get(Usuario, "u"))
        s.commit()
        assert s.scalars(select(Viagem)).all() == []


def test_falha_desfaz_transacao() -> None:
    with pytest.raises((StatementError, TypeError)), nova_sessao() as s:
        repo.salvar(s, "u", {"id": "r1", "nao_serializavel": object()})
    assert storage.listar_viagens_usuario_sync("u") == []


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("postgres://u:s@h:5432/db", "postgresql+psycopg://u:s@h:5432/db"),
        ("postgresql://u:s@h/db", "postgresql+psycopg://u:s@h/db"),
        ("postgresql+psycopg://u@h/db", "postgresql+psycopg://u@h/db"),
        ("sqlite:///x.db", "sqlite:///x.db"),
    ],
)
def test_normalizar_url(entrada: str, esperado: str) -> None:
    assert normalizar_url(entrada) == esperado


def test_importar_json_legado(tmp_path: Path) -> None:
    arquivo = tmp_path / "viagens.json"
    arquivo.write_text(
        json.dumps({"usuarios": {
            "u1": {"roteiros": [_viagem("novo"), _viagem("antigo")]},
            "u2": {"viagens": [_viagem("x")]},
            "lixo": "ignorado",
        }}),
        encoding="utf-8",
    )
    assert importar(arquivo) == (3, 3)
    assert importar(arquivo) == (3, 3)  # idempotente
    assert [v["id"] for v in storage.listar_viagens_usuario_sync("u1")] == ["novo", "antigo"]
    assert len(storage.listar_viagens_usuario_sync("u2")) == 1


def test_migrations_sobem_e_descem(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if not settings.DATABASE_URL.startswith("sqlite"):
        pytest.skip("No Postgres o CI aplica as migrations num banco próprio.")
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{(tmp_path / 'mig.db').as_posix()}")
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")
    tabelas = set(inspect(obter_engine()).get_table_names())
    assert {"usuarios", "viagens", "tokens_revogados"} <= tabelas
    command.downgrade(cfg, "base")
    assert set(inspect(obter_engine()).get_table_names()) <= {"alembic_version"}


def test_readyz_informa_banco(client) -> None:  # type: ignore[no-untyped-def]
    assert client.get("/readyz").json()["database"] is True
