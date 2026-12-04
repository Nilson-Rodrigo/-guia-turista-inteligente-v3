import asyncio
import time

import httpx

from app.schemas.viagem_avancada import MapaRotaRequest
from app.services.rota_service import obter_rota_com_geometria
from app.services.integracao_anp_service import obter_postos_da_rota


async def teste():

    payload = MapaRotaRequest(
        origem_latitude=-5.0892,
        origem_longitude=-42.8034,
        destino_latitude=-4.2710,
        destino_longitude=-41.7770,
        autonomia_km=500,
        margem_seguranca=0.18,
    )

    async with httpx.AsyncClient(timeout=60.0) as client:

        print("Obtendo rota real: Teresina -> Piripiri")

        rota = await obter_rota_com_geometria(
            client,
            payload,
        )

        geometria = rota["geometria"]

        print("Distancia:", rota["distancia_km"], "km")
        print("Duracao:", rota["duracao_minutos"], "minutos")
        print("Pontos da geometria:", len(geometria))

        assert len(geometria) >= 2, "OSRM sem rota valida"

        print("\nConsultando postos proximos da rota...")

        inicio = time.perf_counter()

        resultado = await obter_postos_da_rota(
            client,
            geometria,
        )

        tempo = time.perf_counter() - inicio

        postos = resultado["postos_anp"]

        print("Status ANP:", resultado["postos_anp_status"])
        print("Estados consultados:", resultado["estados_consultados"])
        print("Estados com falha:", resultado["estados_com_falha"])
        print("Postos encontrados:", len(postos))
        print("Tempo de consulta:", round(tempo, 4), "segundos")

        print("\nPrimeiros 10 postos classificados:")

        for posto in postos[:10]:

            print("-" * 50)
            print("Razao social:", posto["razao_social"])
            print("CNPJ:", posto["cnpj"])
            print("Municipio:", posto["municipio"])
            print("UF:", posto["uf"])
            print("Pontuacao:", posto["avaliacao"]["pontuacao"])
            print("Distancia da rota:", posto["distancia_rota_km"], "km")
            print("Tempo de autorizacao:", posto["tempo_autorizacao_anos"])
            print("Combustiveis:", posto["combustiveis"])
            print("Validacao geografica:", posto["validacao_geografica"])

        assert resultado["postos_anp_status"] == "disponivel"
        assert "PI" in resultado["estados_consultados"]
        assert postos, "Nenhum posto encontrado"

        assert all(posto["distancia_rota_km"] <= 2.0 for posto in postos)

        assert len({posto["cnpj"] for posto in postos}) == len(postos)

        print("\nTESTE DE INTEGRACAO CONCLUIDO COM SUCESSO")


if __name__ == "__main__":
    asyncio.run(teste())
