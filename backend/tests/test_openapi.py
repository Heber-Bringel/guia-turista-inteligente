"""Valida a documentação OpenAPI: esquema Bearer, rotas protegidas, respostas de erro, tags e exemplos."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app

ROTAS_PROTEGIDAS: list[tuple[str, str]] = [
    ("post", "/api/v1/auth/logout"),
    ("get", "/api/v1/auth/me"),
    ("post", "/api/v1/roteiros/planejar"),
    ("post", "/api/v1/roteiros/chat"),
    ("post", "/api/v1/roteiros/despachar"),
    ("post", "/api/v1/roteiros/stream-guia"),
    ("get", "/api/v1/roteiros/minhas-viagens"),
    ("get", "/api/v1/roteiros/{roteiro_id}"),
    ("delete", "/api/v1/roteiros/{roteiro_id}"),
    ("patch", "/api/v1/roteiros/{roteiro_id}/visitas"),
    ("post", "/api/v1/roteiros/exportar/gpx"),
    ("post", "/api/v1/roteiros/compartilhar"),
]

ROTAS_PUBLICAS: list[tuple[str, str]] = [
    ("post", "/api/v1/auth/google"),
    ("post", "/api/v1/auth/visitante"),
    ("get", "/healthz"),
    ("get", "/readyz"),
]

ROTAS_SO_DONO_GRAVA: list[tuple[str, str]] = [
    ("post", "/api/v1/roteiros/planejar"),
    ("delete", "/api/v1/roteiros/{roteiro_id}"),
    ("patch", "/api/v1/roteiros/{roteiro_id}/visitas"),
]


@pytest.fixture(scope="module")
def schema() -> dict[str, Any]:
    resposta = TestClient(app).get("/openapi.json")
    assert resposta.status_code == 200
    return resposta.json()


def _operacao(schema: dict[str, Any], metodo: str, caminho: str) -> dict[str, Any]:
    return schema["paths"][caminho][metodo]


def test_metadados_da_api(schema: dict[str, Any]) -> None:
    info = schema["info"]
    assert info["title"]
    assert info["version"]
    assert "Authorize" in info["description"]
    nomes_tags = {tag["name"] for tag in schema["tags"]}
    assert {"Autenticação", "Roteiros", "Telemetria & Suporte ChatOps", "Observabilidade"} <= nomes_tags


def test_esquema_bearer_declarado(schema: dict[str, Any]) -> None:
    esquemas = schema["components"]["securitySchemes"]
    assert esquemas["BearerAuth"] == {
        "type": "http",
        "scheme": "bearer",
        "description": esquemas["BearerAuth"]["description"],
    }


@pytest.mark.parametrize(("metodo", "caminho"), ROTAS_PROTEGIDAS)
def test_rota_protegida_exige_bearer_e_documenta_401(
    schema: dict[str, Any], metodo: str, caminho: str
) -> None:
    operacao = _operacao(schema, metodo, caminho)
    assert {"BearerAuth": []} in operacao.get("security", []), f"{metodo.upper()} {caminho} sem cadeado"
    assert "401" in operacao["responses"]
    exemplo = operacao["responses"]["401"]["content"]["application/json"]["example"]
    assert exemplo["detail"]


@pytest.mark.parametrize(("metodo", "caminho"), ROTAS_PUBLICAS)
def test_rota_publica_sem_cadeado(schema: dict[str, Any], metodo: str, caminho: str) -> None:
    assert "security" not in _operacao(schema, metodo, caminho)


@pytest.mark.parametrize(("metodo", "caminho"), ROTAS_SO_DONO_GRAVA)
def test_rota_de_escrita_documenta_403(schema: dict[str, Any], metodo: str, caminho: str) -> None:
    assert "403" in _operacao(schema, metodo, caminho)["responses"]


def test_respostas_404_409_e_422(schema: dict[str, Any]) -> None:
    assert "404" in _operacao(schema, "get", "/api/v1/roteiros/{roteiro_id}")["responses"]
    planejar = _operacao(schema, "post", "/api/v1/roteiros/planejar")["responses"]
    assert "409" in planejar
    assert "422" in planejar


def test_todas_as_rotas_tem_tag(schema: dict[str, Any]) -> None:
    sem_tag = [
        f"{metodo.upper()} {caminho}"
        for caminho, operacoes in schema["paths"].items()
        for metodo, operacao in operacoes.items()
        if not operacao.get("tags")
    ]
    assert sem_tag == []


@pytest.mark.parametrize(
    "nome",
    ["TokenGoogleRequest", "LoginResponse", "ErroResposta", "MarcarVisitaUpdate", "CompartilharRoteiroRequest"],
)
def test_schemas_tem_exemplo(schema: dict[str, Any], nome: str) -> None:
    assert "example" in schema["components"]["schemas"][nome]
