
import asyncio
import httpx

from app.services.anp_service import consultar_postos_anp
from app.services.postos_rota_service import (
    filtrar_postos_proximos,
)


async def teste():
    geometria = [
        [-41.7800, -4.2500],
        [-41.7770, -4.2700],
        [-41.7770, -4.2900],
        [-41.7800, -4.3200],
    ]

    async with httpx.AsyncClient() as client:
        postos = await consultar_postos_anp(
            client, "PI", "PIRIPIRI"
        )

    proximos = filtrar_postos_proximos(
        postos,
        geometria,
        distancia_maxima_km=2.0,
    )

    print("Total de postos ANP:", len(postos))
    print("Postos proximos da rota:", len(proximos))

    for posto in proximos:
        print("-" * 50)
        print("Razao social:", posto["razao_social"])
        print("CNPJ:", posto["cnpj"])
        print("Municipio:", posto["municipio"])
        print("Pontuacao:", posto["avaliacao"]["pontuacao"])
        print("Distancia da rota:", posto["distancia_rota_km"], "km")
        print("Tempo de autorizacao:", posto["tempo_autorizacao_anos"], "anos")
        print("Combustiveis:", posto["combustiveis"])
        print("Validacao geografica:", posto["validacao_geografica"])

        assert posto["distancia_rota_km"] <= 2.0
        assert posto["latitude"] is not None
        assert posto["longitude"] is not None

    assert proximos, "Nenhum posto encontrado no trecho de teste"

    print("-" * 50)
    print("TESTE CONCLUIDO COM SUCESSO")


if __name__ == "__main__":
    asyncio.run(teste())
