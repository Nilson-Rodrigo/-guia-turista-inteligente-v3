import asyncio
import httpx

from app.services.anp_service import consultar_postos_anp


async def teste():
    async with httpx.AsyncClient() as client:
        postos = await consultar_postos_anp(client, "PI")

    municipios = {posto["municipio"] for posto in postos if posto["municipio"]}

    com_coordenadas = [posto for posto in postos if posto["coordenadas_disponiveis"]]

    print("Total de postos:", len(postos))
    print("Total de municipios:", len(municipios))
    print("Postos com coordenadas:", len(com_coordenadas))
    print("Postos sem coordenadas:", len(postos) - len(com_coordenadas))

    print("\nPrimeiros 20 municipios:")

    for municipio in sorted(municipios)[:20]:
        print("-", municipio)

    assert postos, "Nenhum posto encontrado"
    assert len(municipios) > 1
    assert all(posto["uf"] == "PI" for posto in postos)

    print("\nTESTE ESTADUAL CONCLUIDO COM SUCESSO")


if __name__ == "__main__":
    asyncio.run(teste())
