
import asyncio
import time
from copy import deepcopy

import httpx

from .anp_service import consultar_postos_anp

CACHE_TTL_SEGUNDOS = 24 * 60 * 60

_cache: dict[str, dict] = {}
_locks: dict[str, asyncio.Lock] = {}

async def obter_postos_estado(
    client: httpx.AsyncClient,
    uf: str,
) -> list[dict]:

    uf = uf.strip().upper()

    lock = _locks.setdefault(
        uf,
        asyncio.Lock(),
    )

    async with lock:

        agora = time.monotonic()
        registro = _cache.get(uf)

        if registro is not None:

            idade = agora - registro["consultado_em"]

            if idade < CACHE_TTL_SEGUNDOS:
                return deepcopy(registro["postos"])

        postos = await consultar_postos_anp(
            client,
            uf,
        )

        _cache[uf] = {
            "consultado_em": time.monotonic(),
            "postos": postos,
        }

        return deepcopy(postos)

def consultar_status_cache() -> dict:

    agora = time.monotonic()

    return {
        uf: {
            "total_postos": len(registro["postos"]),
            "idade_segundos": round(
                agora - registro["consultado_em"],
                2,
            ),
            "valido": (
                agora - registro["consultado_em"]
                < CACHE_TTL_SEGUNDOS
            ),
        }
        for uf, registro in _cache.items()
    }

def limpar_cache() -> None:
    _cache.clear()