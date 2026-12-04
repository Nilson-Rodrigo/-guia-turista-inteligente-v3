import asyncio
import httpx

from app.services.anp_service import consultar_postos_anp


async def teste():
    async with httpx.AsyncClient() as client:
        postos = await consultar_postos_anp(client, "PI", "PIRIPIRI")

        print("Total de postos:", len(postos))

        for posto in postos[:5]:
            print("-" * 50)
            print("Razao social:", posto["razao_social"])
            print("CNPJ:", posto["cnpj"])
            print("Avaliacao:", posto["avaliacao"])
            print("Latitude:", posto["latitude"])
            print("Longitude:", posto["longitude"])


if __name__ == "__main__":
    asyncio.run(teste())
