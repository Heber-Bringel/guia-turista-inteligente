"""Validação estática dos workflows do n8n versionados no repositório.

Os JSONs são importados direto no n8n; um erro de sintaxe numa expressão só aparece quando o
workflow roda em produção (foi o que deixou o bot do Telegram mudo). Estes testes pegam isso antes.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest

PASTA_WORKFLOWS = Path(__file__).resolve().parents[2] / "n8n" / "workflows"
ARQUIVOS = sorted(PASTA_WORKFLOWS.glob("*.json"))

# Uma regex literal que começa com "/" vira "//", que o JavaScript lê como comentário:
# no JSON, "/\/+$/" decodifica para "//+$/" e a expressão inteira deixa de compilar.
REGEX_VIRA_COMENTARIO = re.compile(r"[(,=:]\s*//")
# Literais de string ('...', "..." e `...`) saem antes da busca: "https://" dentro deles é legítimo.
LITERAL_STRING = re.compile(r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`(?:\\.|[^`\\])*`")


def _strings(valor: Any) -> list[str]:
    """Todas as strings dentro de um parâmetro de nó, em qualquer profundidade."""
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, dict):
        return [s for v in valor.values() for s in _strings(v)]
    if isinstance(valor, list):
        return [s for v in valor for s in _strings(v)]
    return []


def _nos(arquivo: Path) -> list[dict[str, Any]]:
    return json.loads(arquivo.read_text(encoding="utf-8"))["nodes"]


def test_ha_workflows_versionados() -> None:
    assert len(ARQUIVOS) == 4


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_expressoes_nao_comecam_regex_com_barra_dupla(arquivo: Path) -> None:
    for no in _nos(arquivo):
        for texto in _strings(no.get("parameters", {})):
            if not texto.startswith("="):
                continue
            for expressao in re.findall(r"\{\{(.*?)\}\}", texto, flags=re.DOTALL):
                assert not REGEX_VIRA_COMENTARIO.search(LITERAL_STRING.sub("''", expressao)), (
                    f"{arquivo.name} / {no['name']}: expressão com '//' (regex virou comentário): {expressao}"
                )


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_envios_ao_telegram_e_chamadas_http_tem_retry(arquivo: Path) -> None:
    """Conexões ociosas com o Telegram caem (ECONNRESET); sem retry a resposta do bot se perde."""
    for no in _nos(arquivo):
        if no["type"] == "n8n-nodes-base.telegram" or (
            no["type"] == "n8n-nodes-base.httpRequest" and arquivo.name.startswith(("wf1", "wf2"))
        ):
            assert no.get("retryOnFail") is True, f"{arquivo.name} / {no['name']} sem retryOnFail"
            assert no.get("maxTries", 0) >= 2
