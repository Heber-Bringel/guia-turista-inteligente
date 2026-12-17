"""Testes automatizados de schemas, autenticação (Google/visitante/JWT), logout e autorização."""

import time
from unittest.mock import patch

import jwt
import pytest
import requests
from fastapi.testclient import TestClient
from google.auth import exceptions as google_exceptions
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.security import criar_token_acesso
from app.db.session import nova_sessao
from app.models import TokenRevogado, Usuario, Viagem
from app.schemas.auth import UsuarioRead
from app.schemas.roteiros import MarcarVisitaUpdate, RoteiroCreate, ViagemRead
from app.services.storage_service import (
    obter_viagem_usuario_sync,
    salvar_nova_viagem_sync,
)
from tests.conftest import criar_headers_autenticados


def _payload_planejamento() -> dict[str, object]:
    return {
        "origem_cidade": "Teresina",
        "origem_uf": "PI",
        "destino_cidade": "Parnaíba",
        "destino_uf": "PI",
        "dias_estadia": 2,
        "estilo_viagem": "cultural",
        "preferencia_rota": "rapida",
        "tipo_veiculo": "gasolina",
        "consumo_medio": 12.0,
        "autonomia_km": 500.0,
        "capacidade_veiculo": 50.0,
        "preco_unidade": 5.89,
        "passageiros": 2,
    }


# =============================================================================
# 1. Schemas (Create/Update vs Read com from_attributes=True) e Segredos
# =============================================================================


def test_schemas_read_convertem_models_orm_com_from_attributes() -> None:
    """Garante que UsuarioRead e ViagemRead convertem diretamente models SQLAlchemy."""
    salvar_nova_viagem_sync(
        "usr_schema_orm",
        {"id": "rot_schema_1", "origem": {"cidade": "Teresina", "uf": "PI"}, "destino": {"cidade": "Parnaíba", "uf": "PI"}},
    )
    with nova_sessao() as sessao:
        usuario = sessao.get(Usuario, "usr_schema_orm")
        assert usuario is not None
        usuario_read = UsuarioRead.model_validate(usuario)
        assert usuario_read.id == "usr_schema_orm"
        assert usuario_read.eh_visitante is False

        viagem = sessao.query(Viagem).filter_by(usuario_id="usr_schema_orm").one()
        viagem_read = ViagemRead.model_validate(viagem)
        assert viagem_read.roteiro_id == "rot_schema_1"
        assert viagem_read.origem == "Teresina/PI"
        assert viagem_read.destino == "Parnaíba/PI"


def test_schemas_create_e_update_proibem_campos_extras() -> None:
    """Garante que os schemas de entrada (RoteiroCreate/MarcarVisitaUpdate) mantêm extra='forbid'."""
    dados_roteiro = _payload_planejamento()
    dados_roteiro["extra_proibido"] = 123
    with pytest.raises(ValidationError):
        RoteiroCreate.model_validate(dados_roteiro)

    with pytest.raises(ValidationError):
        MarcarVisitaUpdate.model_validate({"atrativo_id": "atr_1", "visitado": True, "extra": "x"})


def test_segredos_nao_possuem_valor_padrao_fixo_no_codigo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garante que JWT_SECRET e SUPPORT_API_KEY dependam de variáveis de ambiente."""
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("SUPPORT_API_KEY", raising=False)
    cfg_limpa = Settings(_env_file=None)
    assert cfg_limpa.JWT_SECRET == ""
    assert cfg_limpa.SUPPORT_API_KEY == ""


# =============================================================================
# 2. Login Visitante e Login Google (id_token + emissão de JWT HS256 próprio)
# =============================================================================


def test_login_visitante_cria_usuario_e_emite_jwt_restrito(client: TestClient) -> None:
    """Verifica se o login visitante cria registro no banco e emite JWT HS256 com role='visitante'."""
    response = client.post("/api/v1/auth/visitante")
    assert response.status_code == 200
    dados = response.json()

    assert dados["token_type"] == "bearer"
    # O visitante usa o TTL próprio (2 h), não a expiração curta do login Google
    assert dados["expires_in"] == (settings.VISITANTE_TTL_SEGUNDOS // 60) * 60
    token = dados["access_token"]
    assert token.count(".") == 2

    usuario = dados["usuario"]
    assert usuario["modo"] == "visitante"
    assert usuario["foto"] is None
    assert usuario["id"].startswith("visitante_")
    assert usuario["nome"] == "Viajante Visitante"
    assert usuario["accessToken"] == token

    claims = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    assert claims["sub"] == usuario["id"]
    assert claims["role"] == "visitante"
    assert "jti" in claims

    with nova_sessao() as sessao:
        usuario_db = sessao.get(Usuario, usuario["id"])
        assert usuario_db is not None
        assert usuario_db.eh_visitante is True


def test_login_google_valida_id_token_persiste_usuario_e_emite_jwt(client: TestClient) -> None:
    """Verifica fluxo completo de login Google com verificação de id_token e emissão de JWT próprio."""
    payload_jwt = {"credential": "id_token_valido_mock_google"}
    agora = int(time.time())

    with patch("app.core.security.google_id_token.verify_oauth2_token") as mock_verify:
        mock_verify.return_value = {
            "iss": "https://accounts.google.com",
            "aud": settings.GOOGLE_CLIENT_ID,
            "sub": "987654321",
            "name": "Mikaelle Barroso",
            "email": "mikaelle@example.com",
            "picture": "https://example.com/foto.jpg",
            "exp": agora + 3600,
        }
        response = client.post("/api/v1/auth/google", json=payload_jwt)

    assert response.status_code == 200
    dados = response.json()
    assert dados["token_type"] == "bearer"
    usuario = dados["usuario"]
    assert usuario["id"] == "usr_google_987654321"
    assert usuario["nome"] == "Mikaelle Barroso"
    assert usuario["email"] == "mikaelle@example.com"
    assert usuario["modo"] == "google"

    claims = jwt.decode(dados["access_token"], settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    assert claims["sub"] == "usr_google_987654321"
    assert claims["role"] == "google"

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {dados['access_token']}"})
    assert me.status_code == 200
    assert me.json()["id"] == "usr_google_987654321"
    assert me.json()["eh_visitante"] is False


def test_login_google_rejeita_token_invalido_audience_errada_ou_expirado(client: TestClient) -> None:
    """Garante HTTP 401 para id_token com assinatura inválida, aud incorreto ou expirado."""
    payload_jwt = {"credential": "id_token_invalido_google"}

    with patch(
        "app.core.security.google_id_token.verify_oauth2_token",
        side_effect=ValueError("Wrong number of segments in token"),
    ):
        res_assinatura = client.post("/api/v1/auth/google", json=payload_jwt)
        assert res_assinatura.status_code == 401

    with patch("app.core.security.google_id_token.verify_oauth2_token") as mock_verify:
        mock_verify.return_value = {
            "iss": "https://accounts.google.com",
            "aud": "outro-client-id.apps.googleusercontent.com",
            "sub": "123",
            "exp": int(time.time()) + 3600,
        }
        res_aud = client.post("/api/v1/auth/google", json=payload_jwt)
        assert res_aud.status_code == 401

    with patch("app.core.security.google_id_token.verify_oauth2_token") as mock_verify:
        mock_verify.return_value = {
            "iss": "https://accounts.google.com",
            "aud": settings.GOOGLE_CLIENT_ID,
            "sub": "123",
            "exp": int(time.time()) - 10,
        }
        res_exp = client.post("/api/v1/auth/google", json=payload_jwt)
        assert res_exp.status_code == 401


def test_login_google_falha_de_rede_retorna_503(client: TestClient) -> None:
    """Verifica resiliência (503) quando não é possível consultar os certificados do Google."""
    payload_jwt = {"credential": "id_token_qualquer_google"}

    with patch(
        "app.core.security.google_id_token.verify_oauth2_token",
        side_effect=google_exceptions.TransportError(
            requests.exceptions.ConnectionError("Erro de DNS no Google")
        ),
    ):
        response = client.post("/api/v1/auth/google", json=payload_jwt)

    assert response.status_code == 503
    assert "Não foi possível conectar ao serviço de autenticação" in response.json()["detail"]


def test_login_google_sem_client_id_configurado_retorna_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem GOOGLE_CLIENT_ID configurado, o backend não aceita id_token e retorna 503."""
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "")
    response = client.post("/api/v1/auth/google", json={"credential": "id_token_qualquer_google"})
    assert response.status_code == 503


# =============================================================================
# 3. Validação de JWT (401 sem token, expirado, adulterado, revogado no logout)
# =============================================================================


def test_rota_protegida_sem_token_retorna_401(client: TestClient) -> None:
    """Garante que requisições a rotas protegidas sem Bearer Token recebam HTTP 401."""
    response = client.get("/api/v1/roteiros/minhas-viagens")
    assert response.status_code == 401
    assert "Sua sessão expirou ou credenciais ausentes" in response.json()["detail"]


def test_token_expirado_retorna_401(client: TestClient, usuario_teste_id: str) -> None:
    """Garante que um JWT expirado seja rejeitado com HTTP 401."""
    criar_headers_autenticados(usuario_teste_id)
    token_expirado, _jti, _exp, _ttl = criar_token_acesso(
        usuario_id=usuario_teste_id,
        role="google",
        expires_minutes=-5,
    )
    response = client.get(
        "/api/v1/roteiros/minhas-viagens",
        headers={"Authorization": f"Bearer {token_expirado}"},
    )
    assert response.status_code == 401
    assert "expirado" in response.json()["detail"].lower()


def test_token_adulterado_ou_alg_none_retorna_401(client: TestClient, usuario_teste_id: str) -> None:
    """Garante que tokens assinados com outro segredo, adulterados ou alg=none retornem 401."""
    headers = criar_headers_autenticados(usuario_teste_id)
    token_valido = headers["Authorization"].split(" ", 1)[1]
    partes = token_valido.split(".")
    token_adulterado = f"{partes[0]}.{partes[1]}.assinatura_invalida"

    res_adulterado = client.get(
        "/api/v1/roteiros/minhas-viagens",
        headers={"Authorization": f"Bearer {token_adulterado}"},
    )
    assert res_adulterado.status_code == 401

    token_outro_segredo = jwt.encode(
        {
            "sub": usuario_teste_id,
            "role": "google",
            "jti": "jti_falso",
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
        },
        "outro-segredo-completamente-diferente",
        algorithm="HS256",
    )
    res_segredo = client.get(
        "/api/v1/roteiros/minhas-viagens",
        headers={"Authorization": f"Bearer {token_outro_segredo}"},
    )
    assert res_segredo.status_code == 401

    token_sem_alg = jwt.encode(
        {
            "sub": usuario_teste_id,
            "role": "google",
            "jti": "jti_none",
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
        },
        "",
        algorithm="none",
    )
    res_none = client.get(
        "/api/v1/roteiros/minhas-viagens",
        headers={"Authorization": f"Bearer {token_sem_alg}"},
    )
    assert res_none.status_code == 401


def test_logout_revoga_token_e_bloqueia_reutilizacao_com_401(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Após POST /api/v1/auth/logout, o mesmo JWT é gravado em tokens_revogados e passa a dar 401."""
    res_antes = client.get("/api/v1/roteiros/minhas-viagens", headers=auth_headers)
    assert res_antes.status_code == 200

    res_logout = client.post("/api/v1/auth/logout", headers=auth_headers)
    assert res_logout.status_code == 200
    assert "Sessão encerrada com sucesso" in res_logout.json()["mensagem"]

    with nova_sessao() as sessao:
        assert sessao.query(TokenRevogado).count() == 1

    res_depois = client.get("/api/v1/roteiros/minhas-viagens", headers=auth_headers)
    assert res_depois.status_code == 401
    assert "revogado" in res_depois.json()["detail"].lower()


# =============================================================================
# 4. Regressão do ataque X-User-Id, Isolamento de Dono (404) e Visitante (403)
# =============================================================================


def test_ataque_x_user_id_forjado_falha_e_nao_acessa_viagem_de_outro_usuario(
    client: TestClient,
    auth_headers: dict[str, str],
    auth_headers_outro_usuario: dict[str, str],
    outro_usuario_teste_id: str,
) -> None:
    """Teste de regressão: enviar X-User-Id do Usuário B não lista, lê, edita nem apaga viagem dele."""
    viagem_b = {
        "id": "rot_secreto_usuario_b",
        "origem": {"cidade": "Teresina", "uf": "PI"},
        "destino": {"cidade": "Parnaíba", "uf": "PI"},
        "atrativos": [{"id": "atr_b1", "nome": "Delta do Parnaíba", "visitado": False}],
    }
    salvar_nova_viagem_sync(outro_usuario_teste_id, viagem_b)

    # 1. Sem Bearer JWT, apenas com X-User-Id forjado do Usuário B -> 401
    headers_somente_x_user = {"X-User-Id": outro_usuario_teste_id}
    assert client.get("/api/v1/roteiros/minhas-viagens", headers=headers_somente_x_user).status_code == 401
    assert client.delete("/api/v1/roteiros/rot_secreto_usuario_b", headers=headers_somente_x_user).status_code == 401

    # 2. Usuário A autenticado tentando forjar X-User-Id do Usuário B -> X-User-Id é ignorado
    headers_a_forjando_b = {**auth_headers, "X-User-Id": outro_usuario_teste_id}

    res_lista = client.get("/api/v1/roteiros/minhas-viagens", headers=headers_a_forjando_b)
    assert res_lista.status_code == 200
    assert res_lista.json() == []

    assert client.get("/api/v1/roteiros/rot_secreto_usuario_b", headers=headers_a_forjando_b).status_code == 404
    assert (
        client.patch(
            "/api/v1/roteiros/rot_secreto_usuario_b/visitas",
            json={"atrativo_id": "atr_b1", "visitado": True},
            headers=headers_a_forjando_b,
        ).status_code
        == 404
    )
    assert client.delete("/api/v1/roteiros/rot_secreto_usuario_b", headers=headers_a_forjando_b).status_code == 404
    assert (
        client.post(
            "/api/v1/roteiros/exportar/gpx",
            json={"roteiro_id": "rot_secreto_usuario_b"},
            headers=headers_a_forjando_b,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/roteiros/compartilhar",
            json={"roteiro_id": "rot_secreto_usuario_b", "email_destinatario": "a@example.com"},
            headers=headers_a_forjando_b,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/roteiros/despachar",
            json={"roteiro_id": "rot_secreto_usuario_b", "canal": "email", "destinatario": "a@example.com"},
            headers=headers_a_forjando_b,
        ).status_code
        == 404
    )

    # A viagem do Usuário B continua intacta e acessível apenas ao Usuário B
    salvo_b = obter_viagem_usuario_sync(outro_usuario_teste_id, "rot_secreto_usuario_b")
    assert salvo_b is not None
    assert salvo_b["atrativos"][0]["visitado"] is False
    assert client.get("/api/v1/roteiros/rot_secreto_usuario_b", headers=auth_headers_outro_usuario).status_code == 200


def test_visitante_recebe_403_nas_rotas_de_escrita(
    client: TestClient, auth_headers_visitante: dict[str, str]
) -> None:
    """Garante que token de visitante não altera nem exclui viagens (HTTP 403).

    O planejamento é liberado para o visitante, mas não grava nada (ver test_roteiros).
    """
    res_visita = client.patch(
        "/api/v1/roteiros/rot_qualquer/visitas",
        json={"atrativo_id": "atr_1", "visitado": True},
        headers=auth_headers_visitante,
    )
    assert res_visita.status_code == 403

    res_delete = client.delete(
        "/api/v1/roteiros/rot_qualquer",
        headers=auth_headers_visitante,
    )
    assert res_delete.status_code == 403

    # Leitura do próprio perfil e histórico vazio continua permitida (200)
    assert client.get("/api/v1/auth/me", headers=auth_headers_visitante).status_code == 200
    assert client.get("/api/v1/roteiros/minhas-viagens", headers=auth_headers_visitante).status_code == 200
