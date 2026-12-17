"""Importa o viagens.json legado para o banco de DATABASE_URL.

Uso (na pasta backend, depois de `alembic upgrade head`):
    python -m scripts.importar_viagens_json [caminho/do/viagens.json]

Pode rodar mais de uma vez: viagens com o mesmo id são substituídas, não duplicadas.
"""

import json
import sys
from pathlib import Path

from app.core.config import settings
from app.db.session import nova_sessao
from app.repositories import viagens as repo


def importar(caminho: Path) -> tuple[int, int]:
    """Retorna (usuários, viagens) importados."""
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    usuarios = dados.get("usuarios", {}) if isinstance(dados, dict) else {}
    total = 0
    with nova_sessao() as sessao:
        for usuario_id, conteudo in usuarios.items():
            if not isinstance(conteudo, dict):
                continue
            roteiros = conteudo.get("roteiros") or conteudo.get("viagens") or []
            # O JSON guarda a mais recente primeiro; gravamos da mais antiga para manter a ordem.
            for viagem in reversed(roteiros):
                if isinstance(viagem, dict):
                    repo.salvar(sessao, usuario_id, viagem)
                    total += 1
    return len(usuarios), total


if __name__ == "__main__":
    alvo = Path(sys.argv[1]) if len(sys.argv) > 1 else settings.obter_caminho_dados()
    if not alvo.exists():
        sys.exit(f"Arquivo não encontrado: {alvo}")
    n_usuarios, n_viagens = importar(alvo)
    print(f"Importados {n_viagens} roteiros de {n_usuarios} usuários a partir de {alvo}.")
