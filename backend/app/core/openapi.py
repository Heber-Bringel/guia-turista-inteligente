"""Metadados OpenAPI: tags, descrição da API e respostas de erro padronizadas para o /docs."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

DESCRICAO_API = """
API do **Guia do Turista Inteligente**: planejamento de roteiros turísticos com rota, clima,
custos, postos ANP e guia gerado por IA (Gemini), persistência em PostgreSQL e eventos via n8n.

## Como autenticar no /docs
1. Chame `POST /api/v1/auth/visitante` (ou `POST /api/v1/auth/google` com o `credential` do Google).
2. Copie o campo `access_token` da resposta.
3. Clique em **Authorize** (cadeado) e cole o token. Rotas com cadeado passam a enviar
   `Authorization: Bearer <token>`.
4. `POST /api/v1/auth/logout` revoga o token: depois dele, as rotas protegidas respondem **401**.

## Regras de acesso
- Sem token, com token expirado, adulterado ou revogado → **401**.
- Visitante tentando gravar, alterar ou excluir viagem → **403**.
- Viagem de outro usuário → **404** (a API não revela que ela existe).
- Rotas de suporte/ChatOps exigem o cabeçalho `X-Support-Key`.
""".strip()

TAGS_METADATA: list[dict[str, Any]] = [
    {
        "name": "Autenticação",
        "description": "Login Google (id_token verificado no backend), visitante, perfil e logout com revogação do JWT.",
    },
    {
        "name": "Roteiros",
        "description": "Planejamento, histórico, visitas, chat, guia em streaming, exportação e despacho de roteiros. Cada usuário só acessa as próprias viagens.",
    },
    {
        "name": "Telemetria & Suporte ChatOps",
        "description": "Métricas Prometheus e atalhos operacionais do bot Telegram, protegidos por `X-Support-Key`.",
    },
    {
        "name": "Observabilidade",
        "description": "Probes de liveness (`/healthz`) e readiness com checagem do banco (`/readyz`).",
    },
]


class ErroResposta(BaseModel):
    """Formato padrão das respostas de erro da API."""

    model_config = ConfigDict(
        json_schema_extra={"example": {"detail": "Token inválido ou adulterado."}},
    )

    detail: str = Field(..., description="Mensagem legível explicando o erro.")


_ERROS: dict[int, tuple[str, str]] = {
    401: (
        "Não autenticado: token ausente, expirado, adulterado ou revogado.",
        "Sua sessão expirou ou credenciais ausentes. Entre novamente para continuar.",
    ),
    403: (
        "Proibido: visitantes não podem gravar, alterar ou excluir viagens.",
        "Visitantes não possuem permissão para gravar, alterar ou excluir viagens. Faça login com Google.",
    ),
    404: (
        "Recurso não encontrado ou pertencente a outro usuário.",
        "Roteiro não encontrado no histórico deste usuário.",
    ),
    409: (
        "Conflito: um roteiro idêntico já está sendo calculado para este usuário.",
        "Este roteiro já está sendo calculado. Aguarde a conclusão.",
    ),
    503: (
        "Serviço externo ou de autenticação indisponível.",
        "Serviço temporariamente indisponível. Nossa equipe técnica já foi notificada.",
    ),
}


def respostas(*codigos: int) -> dict[int | str, dict[str, Any]]:
    """Monta o parâmetro `responses` de uma rota com descrição e exemplo de cada código de erro.

    O 422 de validação não entra aqui: o FastAPI já o documenta em toda rota com corpo ou parâmetros.
    """
    resultado: dict[int | str, dict[str, Any]] = {}
    for codigo in codigos:
        descricao, exemplo = _ERROS[codigo]
        resultado[codigo] = {
            "model": ErroResposta,
            "description": descricao,
            "content": {"application/json": {"example": {"detail": exemplo}}},
        }
    return resultado
