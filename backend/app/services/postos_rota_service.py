import math

from .anp_service import chave_ordenacao_posto

RAIO_TERRA_KM = 6371.0
DISTANCIA_MAXIMA_KM = 2.0


def distancia_ao_segmento(
    latitude: float,
    longitude: float,
    inicio: list[float],
    fim: list[float],
) -> float:
    escala = math.cos(math.radians(latitude))

    ax = math.radians(inicio[0] - longitude) * escala
    ay = math.radians(inicio[1] - latitude)

    bx = math.radians(fim[0] - longitude) * escala
    by = math.radians(fim[1] - latitude)

    dx = bx - ax
    dy = by - ay

    comprimento = dx * dx + dy * dy

    if comprimento == 0:
        return math.hypot(ax, ay) * RAIO_TERRA_KM

    t = -(ax * dx + ay * dy) / comprimento
    t = max(0.0, min(1.0, t))

    x = ax + t * dx
    y = ay + t * dy

    return math.hypot(x, y) * RAIO_TERRA_KM


def distancia_ate_rota(
    latitude: float,
    longitude: float,
    geometria: list[list[float]],
) -> float:
    if len(geometria) < 2:
        return math.inf

    return min(
        distancia_ao_segmento(
            latitude,
            longitude,
            inicio,
            fim,
        )
        for inicio, fim in zip(
            geometria,
            geometria[1:],
        )
    )


def filtrar_postos_proximos(
    postos: list[dict],
    geometria: list[list[float]],
    distancia_maxima_km: float = DISTANCIA_MAXIMA_KM,
) -> list[dict]:
    resultado = []

    if len(geometria) < 2:
        return resultado

    for posto in postos:
        latitude = posto.get("latitude")
        longitude = posto.get("longitude")

        if latitude is None or longitude is None:
            continue

        distancia = distancia_ate_rota(
            latitude,
            longitude,
            geometria,
        )

        if distancia <= distancia_maxima_km:
            resultado.append(
                {
                    **posto,
                    "distancia_rota_km": round(distancia, 3),
                }
            )

    return sorted(resultado, key=chave_ordenacao_posto)
