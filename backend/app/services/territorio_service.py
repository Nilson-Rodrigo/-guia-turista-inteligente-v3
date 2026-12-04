import asyncio
import math
from typing import Any

import httpx
from shapely.geometry import LineString, shape
from shapely.validation import make_valid

IBGE_URL = "https://servicodados.ibge.gov.br" "/api/v3/malhas/paises/BR"

CODIGOS_UF = {
    "11": "RO",
    "12": "AC",
    "13": "AM",
    "14": "RR",
    "15": "PA",
    "16": "AP",
    "17": "TO",
    "21": "MA",
    "22": "PI",
    "23": "CE",
    "24": "RN",
    "25": "PB",
    "26": "PE",
    "27": "AL",
    "28": "SE",
    "29": "BA",
    "31": "MG",
    "32": "ES",
    "33": "RJ",
    "35": "SP",
    "41": "PR",
    "42": "SC",
    "43": "RS",
    "50": "MS",
    "51": "MT",
    "52": "GO",
    "53": "DF",
}

_malhas_cache: dict[str, Any] = {}
_malhas_lock = asyncio.Lock()


async def carregar_malhas(
    client: httpx.AsyncClient,
) -> dict[str, Any]:

    async with _malhas_lock:

        if _malhas_cache:
            return _malhas_cache

        resposta = await client.get(
            IBGE_URL,
            params={
                "formato": "application/vnd.geo+json",
                "qualidade": "intermediaria",
                "intrarregiao": "UF",
            },
            timeout=120.0,
        )

        resposta.raise_for_status()

        dados = resposta.json()
        malhas = {}

        for feature in dados.get("features", []):

            codigo = str(feature.get("properties", {}).get("codarea"))

            uf = CODIGOS_UF.get(codigo)

            if not uf or not feature.get("geometry"):
                continue

            geometria = shape(feature["geometry"])

            if not geometria.is_valid:
                geometria = make_valid(geometria)

            if not geometria.is_empty:
                malhas[uf] = geometria

        if set(malhas) != set(CODIGOS_UF.values()):
            raise ValueError("Malha territorial do IBGE incompleta")

        _malhas_cache.update(malhas)

        return _malhas_cache


async def identificar_estados_rota(
    client: httpx.AsyncClient,
    geometria: list[list[float]],
    margem_km: float = 2.0,
) -> list[str]:

    if len(geometria) < 2:
        return []

    if not math.isfinite(margem_km) or margem_km < 0:
        raise ValueError("Margem geografica invalida")

    rota = LineString(geometria)

    latitude_maxima = max(abs(ponto[1]) for ponto in geometria)

    escala = max(
        math.cos(math.radians(latitude_maxima)),
        0.1,
    )

    margem_graus = margem_km / (110.0 * escala)

    corredor = rota.buffer(margem_graus) if margem_km > 0 else rota

    malhas = await carregar_malhas(client)

    estados = [
        uf for uf, territorio in malhas.items() if territorio.intersects(corredor)
    ]

    return sorted(estados)
