import asyncio
import httpx

from app.services.territorio_service import (
    carregar_malhas,
    identificar_estados_rota,
)


async def teste():

    rota_piaui = [
        [-42.8034, -5.0892],
        [-42.4600, -5.0380],
        [-42.1900, -4.8300],
        [-41.7770, -4.2710],
    ]

    rota_interestadual = [
        [-42.8034, -5.0892],
        [-42.8400, -5.1000],
        [-42.8440, -5.1100],
    ]

    async with httpx.AsyncClient() as client:

        malhas = await carregar_malhas(client)

        print("Total de malhas:", len(malhas))
        print("Estados disponiveis:", sorted(malhas))

        estados_pi = await identificar_estados_rota(
            client,
            rota_piaui,
        )

        print("\nTeste 1 - Teresina a Piripiri")
        print("Estados identificados:", estados_pi)

        estados_inter = await identificar_estados_rota(
            client,
            rota_interestadual,
        )

        print("\nTeste 2 - Teresina a Timon")
        print("Estados identificados:", estados_inter)

        assert len(malhas) == 27
        assert "PI" in estados_pi
        assert "PI" in estados_inter
        assert "MA" in estados_inter

        print("\nTESTE TERRITORIAL CONCLUIDO COM SUCESSO")


if __name__ == "__main__":
    asyncio.run(teste())
