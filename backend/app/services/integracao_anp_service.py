import asyncio
import logging
from typing import Any

import httpx

from .territorio_service import identificar_estados_rota
from .anp_cache_service import obter_postos_estado
from .postos_rota_service import filtrar_postos_proximos

logger = logging.getLogger(__name__)

DISTANCIA_MAXIMA_KM = 2.0


async def obter_postos_da_rota(
    client: httpx.AsyncClient,
    geometria: list[list[float]],
) -> dict[str, Any]:

    if len(geometria) < 2:
        return {
            "postos_anp": [],
            "postos_anp_status": "rota_indisponivel",
            "estados_consultados": [],
            "estados_com_falha": [],
        }

    try:
        estados = await identificar_estados_rota(
            client,
            geometria,
            margem_km=DISTANCIA_MAXIMA_KM,
        )

    except Exception:
        logger.exception("Falha ao identificar estados da rota")

        return {
            "postos_anp": [],
            "postos_anp_status": "indisponivel",
            "estados_consultados": [],
            "estados_com_falha": [],
        }

    if not estados:
        return {
            "postos_anp": [],
            "postos_anp_status": "sem_estados_identificados",
            "estados_consultados": [],
            "estados_com_falha": [],
        }

    limite = asyncio.Semaphore(3)

    async def consultar_estado(uf):
        async with limite:
            return await obter_postos_estado(
                client,
                uf,
            )

    resultados = await asyncio.gather(
        *[consultar_estado(uf) for uf in estados],
        return_exceptions=True,
    )

    postos = {}
    estados_consultados = []
    estados_com_falha = []

    for uf, resultado in zip(estados, resultados):

        if isinstance(resultado, Exception):

            estados_com_falha.append(uf)

            logger.error(
                "Falha na consulta ANP do estado %s",
                uf,
                exc_info=(
                    type(resultado),
                    resultado,
                    resultado.__traceback__,
                ),
            )

            continue

        estados_consultados.append(uf)

        for posto in resultado:
            if posto.get("cnpj"):
                postos[posto["cnpj"]] = posto

    proximos = await asyncio.to_thread(
        filtrar_postos_proximos,
        list(postos.values()),
        geometria,
        DISTANCIA_MAXIMA_KM,
    )

    if not estados_consultados:
        status = "indisponivel"

    elif estados_com_falha:
        status = "parcial"

    else:
        status = "disponivel"

    return {
        "postos_anp": proximos,
        "postos_anp_status": status,
        "estados_consultados": estados_consultados,
        "estados_com_falha": estados_com_falha,
    }
