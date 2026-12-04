import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ClimaDespacho(BaseModel):
    model_config = ConfigDict(extra="forbid")

    temperatura: str = Field(default="N/D", max_length=80)
    sensacao: str = Field(default="N/D", max_length=80)
    vento: str = Field(default="N/D", max_length=80)


class ConteudoRoteiroDespacho(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origem: str = Field(min_length=2, max_length=120)
    destino: str = Field(min_length=2, max_length=120)
    dias_estadia: int = Field(ge=1, le=30)
    estilo_viagem: str = Field(default="Cultural", max_length=80)
    resumo_rota: str = Field(default="", max_length=1500)
    atrativos: list[str] = Field(default_factory=list, max_length=20)
    gastronomia: list[str] = Field(default_factory=list, max_length=20)
    clima: ClimaDespacho = Field(default_factory=ClimaDespacho)


class SolicitarDespacho(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canal: Literal["email", "whatsapp"]
    destinatario: str = Field(min_length=8, max_length=254)
    roteiro: ConteudoRoteiroDespacho

    @field_validator("destinatario")
    @classmethod
    def validar_destinatario(cls, valor: str, info) -> str:
        valor = valor.strip()
        canal = info.data.get("canal")
        if canal == "email":
            valido = re.fullmatch(
                r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}",
                valor,
                re.IGNORECASE,
            )
        else:
            valido = re.fullmatch(r"\+[1-9]\d{7,14}", valor)
        if not valido:
            raise ValueError(
                "Informe um e-mail válido ou telefone em formato internacional"
            )
        return valor


class AtualizacaoDespacho(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["processando", "falhou"]
    provedor: str = Field(min_length=2, max_length=80)


class ConfirmacaoEntrega(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provedor: str = Field(min_length=2, max_length=80)
    confirmacao_id: str = Field(min_length=1, max_length=200)
    evento_confirmado: Literal["delivered"]


class EstadoDespacho(BaseModel):
    despacho_id: str
    status: Literal[
        "solicitacao_recebida",
        "processando",
        "entregue",
        "falhou",
    ]
    entrega_confirmada: bool
    atualizado_em: str
