from typing import Any

from pydantic import BaseModel, Field


class MapaRotaResponse(BaseModel):
    distancia_km: float
    duracao_minutos: int
    geometria: list[list[float]]
    rotas_alternativas: list[dict[str, Any]]
    paradas: list[dict[str, Any]]
    altimetria: dict[str, Any]

    postos_anp: list[dict[str, Any]] = Field(default_factory=list)

    postos_anp_status: str = "nao_consultado"
