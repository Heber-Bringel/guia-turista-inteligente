"""Paradas de abastecimento/recarga: projeção pela autonomia, postos reais (Overpass) e ranqueamento regulatório ANP.

Cada parada projetada pela autonomia é confirmada pelo posto de melhor `ranking_score` ao redor dela,
cruzando o OpenStreetMap com o catálogo regulatório da ANP (`anp_service`). Se o Overpass falhar, o próprio
catálogo ANP serve de fallback controlado; sem nenhum posto conhecido, a parada fica com a posição estimada.
"""

import asyncio
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging_config import logger
from app.services.anp_service import (
    CATALOGO_ANP,
    calcular_ranking_score,
    posto_do_registro,
    ranquear_postos,
)
from app.services.geo_utils import (
    distancias_acumuladas_km,
    ponto_na_distancia,
    projetar_na_polilinha,
)

# Instância principal e espelho público do Overpass: a principal responde 502/timeout com frequência
URLS_OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")
URL_OVERPASS = URLS_OVERPASS[0]
TIMEOUT_OVERPASS_S = 4.0
# Distância máxima, em km, entre um posto do catálogo ANP e a rota para ele aparecer no mapa
CORREDOR_POSTOS_KM = 3.0

# Reserva mínima (fração da autonomia) com que o veículo deve chegar a uma parada ou ao destino
MARGEM_SEGURANCA = 0.18
# Raio, em metros, da busca de um posto real ao redor da posição projetada
RAIO_BUSCA_M = 10_000
# Teto de paradas por roteiro, para que uma autonomia irreal (ex: 5 km) não gere centenas de marcadores
MAX_PARADAS = 20


def _rotulos(tipo_veiculo: str) -> tuple[str, str, str]:
    """(nome genérico da parada, tag OSM do tipo de posto, nome genérico do posto real)."""
    if tipo_veiculo == "eletrico":
        return "Recarga estimada", "charging_station", "Eletroposto"
    return "Abastecimento estimado", "fuel", "Posto de combustível"


def projetar_paradas(
    coordenadas: list[list[float]],
    distancia_km: float,
    autonomia_km: float,
    tipo_veiculo: str = "gasolina",
    margem: float = MARGEM_SEGURANCA,
) -> list[dict[str, Any]]:
    """Projeta ao longo da polilinha as paradas necessárias para nunca passar da reserva crítica.

    Modelo: tanque/bateria cheio na saída e reabastecimento completo em cada parada. O alcance útil por
    trecho é `autonomia_km * (1 - margem)`; há parada em cada múltiplo dele enquanto ele ficar antes do destino.
    As posições são ESTIMADAS (`estimada=True`): não há garantia de que exista posto naquele ponto.
    """
    if len(coordenadas) < 2 or distancia_km <= 0 or autonomia_km <= 0:
        return []

    alcance_util = autonomia_km * (1.0 - margem)
    if alcance_util <= 0 or distancia_km <= alcance_util:
        return []

    acumuladas = distancias_acumuladas_km(coordenadas)
    # A distância da polilinha simplificada difere da distância viária do OSRM; ajusta a escala
    escala = acumuladas[-1] / distancia_km if distancia_km > 0 else 1.0
    rotulo, _, _ = _rotulos(tipo_veiculo)

    paradas: list[dict[str, Any]] = []
    km = alcance_util
    while km < distancia_km and len(paradas) < MAX_PARADAS:
        lat, lon = ponto_na_distancia(coordenadas, acumuladas, km * escala)
        paradas.append(
            {
                "id": f"parada_estimada_{len(paradas) + 1}",
                "nome": f"{rotulo} (km {round(km)})",
                "latitude": round(lat, 5),
                "longitude": round(lon, 5),
                "distancia_origem_km": round(km, 1),
                "estimada": True,
                "visitado": False,
            }
        )
        km += alcance_util
    return paradas


async def _buscar_postos_osm(
    client: httpx.AsyncClient, lat: float, lon: float, tag_amenity: str
) -> list[dict[str, Any]] | None:
    """Consulta o Overpass ao redor do ponto; devolve os elementos com posição, ou None se o provedor falhar."""
    consulta = (
        f'[out:json][timeout:6];node["amenity"="{tag_amenity}"](around:{RAIO_BUSCA_M},{lat},{lon});out 10;'
    )
    elementos: list[Any] | None = None
    for url in URLS_OVERPASS:
        try:
            resposta = await client.post(
                url,
                data={"data": consulta},
                headers={"User-Agent": "GuiaTuristaInteligente/3.0 (FastAPI)", "Accept": "application/json"},
                timeout=min(settings.TIMEOUT_ROTA, TIMEOUT_OVERPASS_S),
            )
            resposta.raise_for_status()
            elementos = resposta.json().get("elements") or []
            break
        except (httpx.HTTPError, ValueError, AttributeError) as exc:
            logger.warning("Overpass indisponível em %s para (%s, %s): %s", url, lat, lon, type(exc).__name__)
    if elementos is None:
        return None
    return [e for e in elementos if isinstance(e, dict) and "lat" in e and "lon" in e]


# Atributos regulatórios copiados do posto escolhido para a parada (contrato do pop-up ANP no mapa)
CAMPOS_REGULATORIOS = (
    "cnpj",
    "razao_social",
    "avaliacao",
    "tempo_autorizacao_anp",
    "combustiveis",
    "ranking_score",
    "rodovia",
    "municipio",
    "uf",
)


def _aplicar_posto(parada: dict[str, Any], posto: dict[str, Any]) -> None:
    """Confirma a parada no posto escolhido, copiando posição e atributos regulatórios ANP."""
    parada["nome"] = f"{posto['nome']} (km {round(parada['distancia_origem_km'])})"
    parada["latitude"] = round(float(posto["latitude"]), 5)
    parada["longitude"] = round(float(posto["longitude"]), 5)
    parada["id"] = parada["id"].replace("estimada", "posto")
    parada["estimada"] = False
    for campo in CAMPOS_REGULATORIOS:
        if posto.get(campo) not in (None, [], ""):
            parada[campo] = posto[campo]


async def localizar_paradas_async(
    client: httpx.AsyncClient,
    coordenadas: list[list[float]],
    distancia_km: float,
    autonomia_km: float,
    tipo_veiculo: str = "gasolina",
) -> list[dict[str, Any]]:
    """Projeta as paradas e confirma cada uma no posto de melhor ranking regulatório ao redor (em paralelo).

    Parada confirmada: `estimada=False`, com nome, coordenadas e dados ANP (CNPJ, razão social, avaliação,
    tempo de autorização em anos, combustíveis e `ranking_score`) do posto escolhido, até `RAIO_BUSCA_M`
    da posição projetada. O catálogo ANP só vale para combustíveis: eletropostos não são regulados pela ANP.
    Sem posto no OSM nem no catálogo, a parada permanece com a posição projetada e `estimada=True`.
    """
    paradas = projetar_paradas(coordenadas, distancia_km, autonomia_km, tipo_veiculo)
    if not paradas:
        return []

    _, tag_amenity, nome_generico = _rotulos(tipo_veiculo)
    catalogo = () if tipo_veiculo == "eletrico" else CATALOGO_ANP
    achados = await asyncio.gather(
        *(_buscar_postos_osm(client, p["latitude"], p["longitude"], tag_amenity) for p in paradas)
    )

    for parada, elementos in zip(paradas, achados):
        ranking = ranquear_postos(
            parada["latitude"],
            parada["longitude"],
            RAIO_BUSCA_M / 1000,
            elementos,
            catalogo=catalogo,
            nome_generico=nome_generico,
        )
        if ranking:
            _aplicar_posto(parada, ranking[0])
    return paradas


def postos_anp_ao_longo_da_rota(
    coordenadas: list[list[float]],
    tipo_veiculo: str = "gasolina",
    corredor_km: float = CORREDOR_POSTOS_KM,
    catalogo: tuple[dict[str, Any], ...] | list[dict[str, Any]] = CATALOGO_ANP,
    excluir_cnpjs: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Postos regulados do catálogo ANP a até `corredor_km` da rota, na ordem em que aparecem no trajeto.

    Independem da autonomia: mesmo numa rota curta (ex.: Teresina → Piripiri pela BR-343) o viajante vê
    os postos autorizados no caminho, com o pop-up regulatório. O `ranking_score` usa a distância até a
    rota como proximidade. Eletropostos não são regulados pela ANP, então veículo elétrico não recebe postos.
    """
    if tipo_veiculo == "eletrico" or len(coordenadas) < 2:
        return []
    excluir = excluir_cnpjs or set()
    acumuladas = distancias_acumuladas_km(coordenadas)
    postos: list[dict[str, Any]] = []
    for registro in catalogo:
        if registro["cnpj"] in excluir:
            continue
        distancia, ao_longo = projetar_na_polilinha(registro["latitude"], registro["longitude"], coordenadas, acumuladas)
        if distancia > corredor_km:
            continue
        posto = posto_do_registro(registro)
        posto.pop("fonte", None)
        posto.update(
            id=f"posto_anp_{len(postos) + 1}",
            distancia_origem_km=round(ao_longo, 1),
            estimada=False,
            ranking_score=calcular_ranking_score(
                posto.get("avaliacao"), posto.get("tempo_autorizacao_anp"), distancia, corredor_km
            ),
        )
        postos.append(posto)
    postos.sort(key=lambda p: p["distancia_origem_km"])
    for indice, posto in enumerate(postos, start=1):
        posto["id"] = f"posto_anp_{indice}"
    return postos
