import asyncio
import time

import httpx

from app.services.anp_cache_service import (
    obter_postos_estado,
    consultar_status_cache,
    limpar_cache,
)


async def teste():

    limpar_cache()
    requisicoes = 0

    async def contar_requisicao(request):
        nonlocal requisicoes
        requisicoes += 1

    async with httpx.AsyncClient(
        event_hooks={"request": [contar_requisicao]}
    ) as client:

        print("Primeira consulta ao Piaui...")

        inicio = time.perf_counter()

        postos1 = await obter_postos_estado(
            client,
            "PI",
        )

        tempo1 = time.perf_counter() - inicio
        requisicoes1 = requisicoes

        print("Total de postos:", len(postos1))
        print("Tempo:", round(tempo1, 4), "segundos")
        print("Requisicoes HTTP:", requisicoes1)

        print("\nSegunda consulta ao Piaui...")

        inicio = time.perf_counter()

        postos2 = await obter_postos_estado(
            client,
            "PI",
        )

        tempo2 = time.perf_counter() - inicio

        print("Total de postos:", len(postos2))
        print("Tempo:", round(tempo2, 4), "segundos")
        print(
            "Novas requisicoes HTTP:",
            requisicoes - requisicoes1,
        )

        print("\nStatus do cache:")
        print(consultar_status_cache())

        assert postos1
        assert postos1 == postos2
        assert requisicoes1 > 0
        assert requisicoes == requisicoes1
        assert consultar_status_cache()["PI"]["valido"]

        print("\nTESTE DE CACHE CONCLUIDO COM SUCESSO")


if __name__ == "__main__":
    asyncio.run(teste())
