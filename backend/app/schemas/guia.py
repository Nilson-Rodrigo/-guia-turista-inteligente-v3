from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PreferenciasGuia(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ritmo: Literal["tranquilo", "moderado", "intenso"] = "moderado"
    acompanhantes: str = Field(default="", max_length=160)
    preferencias_gastronomicas: str = Field(default="", max_length=300)
    interesses_turisticos: list[str] = Field(default_factory=list, max_length=10)


class MensagemGuia(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1500)


class GuiaStreamRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destino: str = Field(min_length=2, max_length=100)
    dias_estadia: int = Field(default=2, ge=1, le=5)
    estilo_viagem: str = Field(default="Cultural", max_length=80)
    idioma: Literal["pt", "en", "es", "fr", "zh", "hi", "ar", "ru"] | None = None
    preferencias: PreferenciasGuia = Field(default_factory=PreferenciasGuia)
    historico: list[MensagemGuia] = Field(default_factory=list, max_length=20)
    pergunta: str | None = Field(default=None, max_length=1000)
    clima_info: dict[str, str] = Field(default_factory=dict)
    atrativos: list[str] = Field(default_factory=list, max_length=30)
    gastronomia: list[str] = Field(default_factory=list, max_length=30)
