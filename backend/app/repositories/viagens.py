"""Repositório de viagens no banco relacional (PostgreSQL em produção, SQLite nos testes).

Toda consulta filtra por `usuario_id`: um usuário nunca alcança viagem de outro por este módulo.
"""

import copy
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models import Usuario, Viagem
from app.models._tipos import agora_utc


def _texto_local(viagem: dict[str, Any], *chaves: str) -> str | None:
    """Extrai um rótulo curto (ex.: 'Teresina/PI') para colunas de consulta rápida."""
    for chave in chaves:
        valor = viagem.get(chave)
        if isinstance(valor, str) and valor:
            return valor[:200]
        if isinstance(valor, dict):
            nome = valor.get("cidade") or valor.get("nome")
            if isinstance(nome, str) and nome:
                uf = valor.get("uf")
                return (f"{nome}/{uf}" if uf else nome)[:200]
    return None


def garantir_usuario(sessao: Session, usuario_id: str) -> None:
    """Cria o usuário na primeira gravação. `ON CONFLICT DO NOTHING` evita erro se duas requisições chegarem juntas."""
    dialeto = sessao.get_bind().dialect.name
    insert = pg_insert if dialeto == "postgresql" else sqlite_insert
    sessao.execute(
        insert(Usuario)
        .values(id=usuario_id, eh_visitante=usuario_id.startswith("visitante_"), criado_em=agora_utc())
        .on_conflict_do_nothing(index_elements=["id"])
    )


def salvar(sessao: Session, usuario_id: str, viagem: dict[str, Any]) -> dict[str, Any]:
    """Grava a viagem; se já existir com o mesmo id para o usuário, substitui e ela passa a ser a mais recente."""
    garantir_usuario(sessao, usuario_id)
    roteiro_id = str(viagem.get("id") or "")
    if roteiro_id:
        sessao.execute(
            delete(Viagem).where(Viagem.usuario_id == usuario_id, Viagem.roteiro_id == roteiro_id)
        )
    sessao.add(
        Viagem(
            roteiro_id=roteiro_id,
            usuario_id=usuario_id,
            origem=_texto_local(viagem, "origem", "origem_cidade"),
            destino=_texto_local(viagem, "destino", "destino_cidade"),
            dados=copy.deepcopy(viagem),
        )
    )
    sessao.commit()
    return viagem


def listar(sessao: Session, usuario_id: str) -> list[dict[str, Any]]:
    """Viagens do usuário, da mais recente para a mais antiga."""
    linhas = sessao.scalars(
        select(Viagem).where(Viagem.usuario_id == usuario_id).order_by(Viagem.pk.desc())
    )
    return [copy.deepcopy(v.dados) for v in linhas]


def _buscar(sessao: Session, usuario_id: str, roteiro_id: str) -> Viagem | None:
    return sessao.scalars(
        select(Viagem).where(Viagem.usuario_id == usuario_id, Viagem.roteiro_id == roteiro_id)
    ).first()


def obter(sessao: Session, usuario_id: str, roteiro_id: str) -> dict[str, Any] | None:
    """Uma viagem do usuário pelo id, ou None se não existir ou for de outro usuário."""
    linha = _buscar(sessao, usuario_id, roteiro_id)
    return copy.deepcopy(linha.dados) if linha else None


def deletar(sessao: Session, usuario_id: str, roteiro_id: str) -> bool:
    """Apaga a viagem do usuário. True se apagou."""
    resultado = sessao.execute(
        delete(Viagem).where(Viagem.usuario_id == usuario_id, Viagem.roteiro_id == roteiro_id)
    )
    sessao.commit()
    return bool(resultado.rowcount)


def marcar_visitado(
    sessao: Session, usuario_id: str, roteiro_id: str, atrativo_id: str, visitado: bool
) -> dict[str, Any] | None:
    """Marca um atrativo ou parada como visitado dentro do documento da viagem."""
    linha = _buscar(sessao, usuario_id, roteiro_id)
    if linha is None:
        return None
    dados = copy.deepcopy(linha.dados)
    alterado = False
    for chave in ("atrativos", "paradas"):
        for item in dados.get(chave) or []:
            if isinstance(item, dict) and item.get("id") == atrativo_id:
                item["visitado"] = visitado
                alterado = True
    if alterado:
        linha.dados = dados
        flag_modified(linha, "dados")
        sessao.commit()
    return dados
