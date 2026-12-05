import logging
import unicodedata
from typing import Any
from uuid import uuid4

import httpx
from fastapi import BackgroundTasks, HTTPException

from ..core.circuit_breaker import providers_breakers
from ..core.config import get_settings
from .n8n_service import post_webhook, schedule_dlq

logger = logging.getLogger(__name__)


async def buscar_coordenadas(
    client: httpx.AsyncClient,
    cidade: str,
    uf: str,
) -> dict[str, Any]:
    try:
        response = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={
                "name": cidade,
                "count": 10,
                "language": "pt",
                "format": "json",
                "countryCode": "BR",
            },
        )
        response.raise_for_status()
        resultados = response.json().get("results", [])
        estados = dict(zip("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split(), ["Acre","Alagoas","Amapá","Amazonas","Bahia","Ceará","Distrito Federal","Espírito Santo","Goiás","Maranhão","Mato Grosso","Mato Grosso do Sul","Minas Gerais","Pará","Paraíba","Paraná","Pernambuco","Piauí","Rio de Janeiro","Rio Grande do Norte","Rio Grande do Sul","Rondônia","Roraima","Santa Catarina","São Paulo","Sergipe","Tocantins"]))

        def norm(text):
            return "".join(
                character
                for character in unicodedata.normalize("NFD", text.lower())
                if unicodedata.category(character) != "Mn"
            )

        resultado = next(
            (
                item
                for item in resultados
                if norm(str(item.get("admin1", "")))
                in [norm(uf), norm(estados[uf])]
            ),
            None,
        )
        if not resultado:
            raise HTTPException(422, "Cidade não localizada na UF informada")
        return {
            "latitude": float(resultado["latitude"]),
            "longitude": float(resultado["longitude"]),
            "nome": f"{resultado.get('name', cidade)} - {uf}",
        }
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        raise HTTPException(503, "Geocodificação indisponível; tente novamente")


async def obter_clima(
    client: httpx.AsyncClient,
    latitude: float,
    longitude: float,
    background_tasks: BackgroundTasks | None = None,
    language: str = "pt",
) -> dict[str, str]:
    fallback = {"temperatura": "N/D", "umidade": "N/D", "vento": "N/D"}
    if latitude == 0.0 and longitude == 0.0:
        return fallback
    settings = get_settings()
    if settings.n8n_climate_webhook_url:
        try:
            result = await post_webhook(
                "climate",
                {
                    "correlation_id": str(uuid4()),
                    "latitude": latitude,
                    "longitude": longitude,
                    "language": language,
                },
            )
            weather = result.get("weather", result.get("clima", {}))
            if not isinstance(weather, dict):
                raise ValueError("Resposta climática do workflow inválida")
            temperature = weather.get("temperatura")
            wind = weather.get("vento")
            if not isinstance(temperature, str) or not isinstance(wind, str):
                raise ValueError("Resposta climática do workflow incompleta")
            normalized = {
                "temperatura": temperature[:80],
                "sensacao": str(weather.get("sensacao", "N/D"))[:80],
                "umidade": str(weather.get("umidade", "N/D"))[:80],
                "vento": wind[:80],
            }
            guidance = result.get("guidance", result.get("orientacao_turistica"))
            if isinstance(guidance, str) and guidance.strip():
                normalized["orientacao_turistica"] = guidance[:1000]
            return normalized
        except Exception as error:
            if background_tasks is not None:
                schedule_dlq(background_tasks, "turismo-clima", error)
            logger.warning(
                "Climate workflow unavailable (%s); using Open-Meteo fallback",
                type(error).__name__,
            )
    try:
        response = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m",
                "timezone": "auto",
            },
        )
        response.raise_for_status()
        current = response.json()["current"]
        units = response.json().get("current_units", {})
        return {
            "temperatura": f"{current['temperature_2m']} {units.get('temperature_2m', '°C')}",
            "sensacao": str(current.get("apparent_temperature", "N/D")) + " °C",
            "umidade": f"{current['relative_humidity_2m']} {units.get('relative_humidity_2m', '%')}",
            "vento": f"{current['wind_speed_10m']} {units.get('wind_speed_10m', 'km/h')}",
        }
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return fallback


def proteger(nome, func):
    async def chamada(*args, **kwargs):
        circuito = providers_breakers[nome]
        if circuito.state == "open":
            raise HTTPException(503, f"Serviço {nome} temporariamente indisponível")
        try:
            resultado = await func(*args, **kwargs)
            falhou = (
                resultado.get("temperatura") == "N/D"
                or resultado.get("tempo") == "N/D"
            )
            if falhou:
                circuito.record_failure()
            else:
                circuito.record_success()
            return resultado
        except Exception:
            circuito.record_failure()
            raise

    return chamada


buscar_coordenadas = proteger("geocoding", buscar_coordenadas)
obter_clima = proteger("weather", obter_clima)
