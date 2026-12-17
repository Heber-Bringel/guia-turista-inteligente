"""Funções geométricas puras sobre polilinhas GeoJSON, cujas coordenadas seguem a ordem [longitude, latitude]."""

import math
from itertools import pairwise

RAIO_TERRA_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância em km, sobre a esfera, entre dois pontos dados em graus."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * RAIO_TERRA_KM * math.asin(min(1.0, math.sqrt(a)))


def distancias_acumuladas_km(coordenadas: list[list[float]]) -> list[float]:
    """Distância percorrida desde o primeiro ponto até cada vértice (o primeiro vale 0.0)."""
    acumuladas = [0.0]
    for (lon_a, lat_a), (lon_b, lat_b) in pairwise(coordenadas):
        acumuladas.append(acumuladas[-1] + haversine_km(lat_a, lon_a, lat_b, lon_b))
    return acumuladas


def ponto_na_distancia(
    coordenadas: list[list[float]], acumuladas: list[float], alvo_km: float
) -> tuple[float, float]:
    """Interpola linearmente o ponto (latitude, longitude) situado a `alvo_km` do início da polilinha."""
    if alvo_km <= 0.0:
        return coordenadas[0][1], coordenadas[0][0]
    if alvo_km >= acumuladas[-1]:
        return coordenadas[-1][1], coordenadas[-1][0]

    # Busca binária do segmento que contém o alvo
    baixo, alto = 0, len(acumuladas) - 1
    while alto - baixo > 1:
        meio = (baixo + alto) // 2
        if acumuladas[meio] <= alvo_km:
            baixo = meio
        else:
            alto = meio

    trecho = acumuladas[alto] - acumuladas[baixo]
    fracao = (alvo_km - acumuladas[baixo]) / trecho if trecho > 0 else 0.0
    lon = coordenadas[baixo][0] + (coordenadas[alto][0] - coordenadas[baixo][0]) * fracao
    lat = coordenadas[baixo][1] + (coordenadas[alto][1] - coordenadas[baixo][1]) * fracao
    return lat, lon


def projetar_na_polilinha(
    lat: float, lon: float, coordenadas: list[list[float]], acumuladas: list[float]
) -> tuple[float, float]:
    """(distância em km do ponto até a polilinha, km percorridos na polilinha até o ponto mais próximo).

    Cada segmento é tratado num plano local (equiretangular), preciso o bastante para segmentos de
    rodovia de poucos km; a distância final é medida com Haversine até o ponto projetado.
    """
    if not coordenadas:
        return math.inf, 0.0
    if len(coordenadas) == 1:
        return haversine_km(lat, lon, coordenadas[0][1], coordenadas[0][0]), 0.0

    melhor_dist, melhor_ao_longo = math.inf, 0.0
    cos_lat = math.cos(math.radians(lat))
    for i, ((lon_a, lat_a), (lon_b, lat_b)) in enumerate(pairwise(coordenadas)):
        # Plano local em graus, com a longitude escalada pelo cosseno da latitude
        ax, ay = (lon_a - lon) * cos_lat, lat_a - lat
        bx, by = (lon_b - lon) * cos_lat, lat_b - lat
        dx, dy = bx - ax, by - ay
        comprimento2 = dx * dx + dy * dy
        t = 0.0 if comprimento2 == 0 else min(1.0, max(0.0, -(ax * dx + ay * dy) / comprimento2))
        lat_p, lon_p = lat_a + t * (lat_b - lat_a), lon_a + t * (lon_b - lon_a)
        dist = haversine_km(lat, lon, lat_p, lon_p)
        if dist < melhor_dist:
            melhor_dist = dist
            melhor_ao_longo = acumuladas[i] + t * (acumuladas[i + 1] - acumuladas[i])
    return melhor_dist, melhor_ao_longo
