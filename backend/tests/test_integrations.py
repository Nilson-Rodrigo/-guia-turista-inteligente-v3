import asyncio
import json

import httpx
import pytest
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient

from backend.app.core.circuit_breaker import providers_breakers
from backend.app.core.config import get_settings
from backend.app.core.session import sessions
from backend.app.main import app
from backend.app.services import despacho_service, n8n_service, storage_service
from backend.app.services.gemini_service import (
    IDIOMAS,
    _prompt,
    selecionar_idioma,
)

SUPPORT_KEY = "test-support-key-" + ("s" * 40)
DELIVERY_KEY = "test-delivery-key-" + ("d" * 40)
DISPATCH_BODY = {
    "canal": "email",
    "destinatario": "traveler@example.test",
    "roteiro": {
        "origem": "Teresina - PI",
        "destino": "Piripiri - PI",
        "dias_estadia": 2,
        "estilo_viagem": "Cultural",
        "resumo_rota": "165 km",
        "atrativos": ["Parque Nacional de Sete Cidades"],
        "gastronomia": ["Maria Isabel"],
        "clima": {
            "temperatura": "28 °C",
            "sensacao": "30 °C",
            "vento": "10 km/h",
        },
    },
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    sessions.clear()
    despacho_service._despachos.clear()
    for breaker in providers_breakers.values():
        breaker.record_success()
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "support_api_key", SUPPORT_KEY)
    monkeypatch.setattr(settings, "delivery_receipt_key", DELIVERY_KEY)
    monkeypatch.setattr(settings, "n8n_webhook_auth_token", "n" * 40)
    monkeypatch.setattr(settings, "n8n_dlq_webhook_url", "")
    monkeypatch.setattr(settings, "n8n_dispatch_webhook_url", "")
    monkeypatch.setattr(settings, "n8n_climate_webhook_url", "")
    monkeypatch.setattr(storage_service, "DATA_FILE", tmp_path / "viagens.json")

    def provider(request):
        if "geocoding" in str(request.url):
            city = request.url.params["name"]
            state = "Pernambuco" if city == "Recife" else "Bahia"
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "name": city,
                            "admin1": state,
                            "latitude": -8,
                            "longitude": -35,
                        }
                    ]
                },
            )
        if "forecast" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "current": {
                        "temperature_2m": 28,
                        "apparent_temperature": 30,
                        "relative_humidity_2m": 70,
                        "wind_speed_10m": 12,
                    }
                },
            )
        if "elevation" in str(request.url):
            return httpx.Response(200, json={"elevation": [100, 200]})
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "distance": 800000,
                        "duration": 36000,
                        "geometry": {
                            "coordinates": [[-35, -8], [-38, -13]]
                        },
                    }
                ]
            },
        )

    with TestClient(app) as test_client:
        original_client = app.state.http_client
        mocked_client = httpx.AsyncClient(
            transport=httpx.MockTransport(provider)
        )
        app.state.http_client = mocked_client
        yield test_client
        asyncio.run(mocked_client.aclose())
        app.state.http_client = original_client


@pytest.fixture
def user_headers(client):
    response = client.post("/api/v1/auth/demo")
    return {"X-User-Id": response.json()["usuario"]["id"]}


def test_accept_language_negotiates_supported_languages():
    assert selecionar_idioma(None, "fr-CA,es;q=0.8") == "fr"
    assert selecionar_idioma(None, "de-DE,zh-CN;q=0.9") == "zh"
    assert selecionar_idioma("ru", "fr;q=1.0") == "ru"
    assert selecionar_idioma(None, "de-DE") == "pt"
    assert {
        selecionar_idioma(language, None) for language in IDIOMAS
    } == set(IDIOMAS)


def test_gemini_context_preserves_names_and_preferences():
    prompt = _prompt(
        "Teresina",
        3,
        "Cultural",
        {"temperatura": "28 °C"},
        ["Parque Nacional de Sete Cidades"],
        ["Maria Isabel"],
        "en",
        {
            "ritmo": "tranquilo",
            "acompanhantes": "família",
            "preferencias_gastronomicas": "vegetariana",
            "interesses_turisticos": ["patrimônio"],
        },
        [{"role": "user", "content": "Mais natureza"}],
        "Ajuste para crianças",
    )
    assert "English" in prompt
    assert "Parque Nacional de Sete Cidades" in prompt
    assert "Maria Isabel" in prompt
    assert "vegetariana" in prompt
    assert "Mais natureza" in prompt
    assert "Ajuste para crianças" in prompt


def test_stream_uses_accept_language_for_friendly_fallback(
    client,
    user_headers,
):
    response = client.post(
        "/api/v1/roteiros/stream-guia",
        headers={**user_headers, "Accept-Language": "hi-IN,fr;q=0.8"},
        json={"destino": "Teresina"},
    )
    event = json.loads(response.text.split("data: ", 1)[1].split("\n", 1)[0])
    assert event["fallback"] is True
    assert "उपलब्ध नहीं" in event["chunk"]


def test_support_endpoints_reject_missing_and_wrong_keys(client):
    path = "/api/v1/internal/status"
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"X-Support-Key": "wrong"}).status_code == 401
    response = client.get(path, headers={"X-Support-Key": SUPPORT_KEY})
    assert response.status_code == 200
    assert "servicos" in response.json()


def test_support_key_must_be_configured(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "support_api_key", "")
    response = client.get(
        "/api/v1/internal/status",
        headers={"X-Support-Key": ""},
    )
    assert response.status_code == 503


def test_support_key_example_placeholder_is_rejected(client, monkeypatch):
    placeholder = "replace_with_random_secret_at_least_32_characters"
    monkeypatch.setattr(get_settings(), "support_api_key", placeholder)
    response = client.get(
        "/api/v1/internal/status",
        headers={"X-Support-Key": placeholder},
    )
    assert response.status_code == 503


def test_delivery_receipt_key_example_placeholder_is_rejected(
    client,
    user_headers,
    monkeypatch,
):
    async def accepted(*args, **kwargs):
        return {}

    monkeypatch.setattr(despacho_service, "post_webhook", accepted)
    dispatch = client.post(
        "/api/v1/roteiros/despachar",
        headers=user_headers,
        json=DISPATCH_BODY,
    ).json()
    placeholder = "replace_with_a_separate_random_receipt_secret"
    monkeypatch.setattr(get_settings(), "delivery_receipt_key", placeholder)
    response = client.post(
        f"/api/v1/internal/despachos/{dispatch['despacho_id']}/entrega",
        headers={
            "X-Support-Key": SUPPORT_KEY,
            "X-Delivery-Receipt-Key": placeholder,
        },
        json={
            "provedor": "mock-provider",
            "confirmacao_id": "untrusted",
            "evento_confirmado": "delivered",
        },
    )
    assert response.status_code == 503


def test_public_metrics_are_removed_or_protected(client, user_headers):
    assert client.get("/metrics").status_code == 404
    response = client.get(
        "/api/v1/telemetria/resumo",
        headers=user_headers,
    )
    assert response.status_code == 401
    protected = client.get(
        "/api/v1/internal/telemetria",
        headers={"X-Support-Key": SUPPORT_KEY},
    )
    assert protected.status_code == 200
    assert "circuitos" in protected.json()


def test_dlq_control_endpoint_uses_background_tasks(
    client,
    monkeypatch,
):
    sent = []

    async def capture(event):
        sent.append(event)

    monkeypatch.setattr(
        "backend.app.routers.internal.send_dlq_event",
        capture,
    )
    response = client.post(
        "/api/v1/internal/testardlq",
        headers={"X-Support-Key": SUPPORT_KEY},
    )
    assert response.status_code == 202
    assert len(sent) == 1
    assert sent[0]["correlation_id"] == response.json()["correlation_id"]
    assert sent[0]["service"] == "teste-controlado-dlq"


def test_dlq_sanitizes_credentials_and_personal_data():
    event = n8n_service.build_failure_event(
        "test",
        RuntimeError(
            "Authorization: Bearer secret-token user@example.test "
            "phone +15551234567"
        ),
    )
    serialized = json.dumps(event)
    assert "secret-token" not in serialized
    assert "user@example.test" not in serialized
    assert "+15551234567" not in serialized
    assert len(event["correlation_id"]) == 36


def test_dlq_failure_does_not_schedule_recursive_dlq(monkeypatch, caplog):
    calls = []

    async def fail_again(*args, **kwargs):
        calls.append((args, kwargs))
        raise RuntimeError("DLQ offline")

    monkeypatch.setattr(n8n_service, "post_webhook", fail_again)
    asyncio.run(n8n_service.send_dlq_event({"correlation_id": "id"}))
    assert len(calls) == 1
    assert "DLQ webhook unavailable" in caplog.text


def test_schedule_dlq_registers_background_task():
    tasks = BackgroundTasks()
    correlation_id = n8n_service.schedule_dlq(
        tasks,
        "clima",
        RuntimeError("serviço externo indisponível"),
    )
    assert len(tasks.tasks) == 1
    assert tasks.tasks[0].func is n8n_service.send_dlq_event
    assert tasks.tasks[0].args[0]["correlation_id"] == correlation_id


def test_dispatch_validates_recipient_and_returns_received_not_delivered(
    client,
    user_headers,
    monkeypatch,
):
    async def accepted(*args, **kwargs):
        return {"status": "accepted"}

    monkeypatch.setattr(despacho_service, "post_webhook", accepted)
    invalid = client.post(
        "/api/v1/roteiros/despachar",
        headers=user_headers,
        json={**DISPATCH_BODY, "destinatario": "not-an-email"},
    )
    assert invalid.status_code == 422

    response = client.post(
        "/api/v1/roteiros/despachar",
        headers=user_headers,
        json=DISPATCH_BODY,
    )
    assert response.status_code == 202
    assert response.json()["status"] == "solicitacao_recebida"
    assert response.json()["entrega_confirmada"] is False
    state = client.get(
        "/api/v1/roteiros/despachos/" + response.json()["despacho_id"],
        headers=user_headers,
    )
    assert state.json()["status"] == "processando"
    assert state.json()["entrega_confirmada"] is False


def test_dispatch_delivery_requires_explicit_provider_confirmation(
    client,
    user_headers,
    monkeypatch,
):
    async def accepted(*args, **kwargs):
        return {}

    monkeypatch.setattr(despacho_service, "post_webhook", accepted)
    response = client.post(
        "/api/v1/roteiros/despachar",
        headers=user_headers,
        json=DISPATCH_BODY,
    )
    dispatch_id = response.json()["despacho_id"]
    support_headers = {"X-Support-Key": SUPPORT_KEY}

    invalid = client.post(
        f"/api/v1/internal/despachos/{dispatch_id}/status",
        headers=support_headers,
        json={
            "status": "entregue",
            "provedor": "mock",
            "confirmacao_id": "receipt",
        },
    )
    assert invalid.status_code == 422

    no_receipt_key = client.post(
        f"/api/v1/internal/despachos/{dispatch_id}/entrega",
        headers=support_headers,
        json={
            "provedor": "mock-provider",
            "confirmacao_id": "mock-delivery-receipt",
            "evento_confirmado": "delivered",
        },
    )
    assert no_receipt_key.status_code == 401

    delivered = client.post(
        f"/api/v1/internal/despachos/{dispatch_id}/entrega",
        headers={
            **support_headers,
            "X-Delivery-Receipt-Key": DELIVERY_KEY,
        },
        json={
            "provedor": "mock-provider",
            "confirmacao_id": "mock-delivery-receipt",
            "evento_confirmado": "delivered",
        },
    )
    assert delivered.status_code == 200
    assert delivered.json()["entrega_confirmada"] is True
    state = client.get(
        f"/api/v1/roteiros/despachos/{dispatch_id}",
        headers=user_headers,
    )
    assert state.json()["status"] == "entregue"


def test_unconfigured_n8n_dispatch_is_reported_as_failed(
    client,
    user_headers,
):
    response = client.post(
        "/api/v1/roteiros/despachar",
        headers=user_headers,
        json=DISPATCH_BODY,
    )
    state = client.get(
        "/api/v1/roteiros/despachos/" + response.json()["despacho_id"],
        headers=user_headers,
    )
    assert response.status_code == 202
    assert state.json()["status"] == "falhou"
    assert state.json()["entrega_confirmada"] is False


def test_dispatch_is_isolated_to_requesting_user(
    client,
    user_headers,
    monkeypatch,
):
    async def accepted(*args, **kwargs):
        return {}

    monkeypatch.setattr(despacho_service, "post_webhook", accepted)
    response = client.post(
        "/api/v1/roteiros/despachar",
        headers=user_headers,
        json=DISPATCH_BODY,
    )
    other_user = client.post("/api/v1/auth/demo").json()["usuario"]["id"]
    hidden = client.get(
        "/api/v1/roteiros/despachos/" + response.json()["despacho_id"],
        headers={"X-User-Id": other_user},
    )
    assert hidden.status_code == 404


def test_dispatch_content_html_escapes_user_provided_values():
    content = despacho_service.preparar_conteudo(
        despacho_service.ConteudoRoteiroDespacho(
            origem="A <origem>",
            destino="Destino",
            dias_estadia=1,
            atrativos=["<script>alert(1)</script>"],
        )
    )
    assert "<script>" not in content["html"]
    assert "&lt;script&gt;" in content["html"]


def test_whatsapp_requires_international_phone_format(client, user_headers):
    body = {**DISPATCH_BODY, "canal": "whatsapp", "destinatario": "555-123"}
    response = client.post(
        "/api/v1/roteiros/despachar",
        headers=user_headers,
        json=body,
    )
    assert response.status_code == 422


def test_climate_workflow_is_used_when_configured(monkeypatch):
    from backend.app.services import clima_service

    monkeypatch.setattr(
        get_settings(),
        "n8n_climate_webhook_url",
        "https://n8n.example.test/webhook/turismo-clima",
    )
    calls = []

    async def workflow(kind, payload):
        calls.append((kind, payload))
        return {
            "weather": {
                "temperatura": "27 °C",
                "sensacao": "29 °C",
                "vento": "9 km/h",
            },
            "guidance": "Consulte a previsão próxima do passeio.",
        }

    monkeypatch.setattr(clima_service, "post_webhook", workflow)
    result = asyncio.run(
        clima_service.obter_clima(
            None,
            -5.08,
            -42.8,
            language="fr",
        )
    )
    assert calls[0][0] == "climate"
    assert calls[0][1]["language"] == "fr"
    assert result["temperatura"] == "27 °C"
    assert result["orientacao_turistica"].startswith("Consulte")


def test_alternative_route_queries_anp_using_its_own_geometry(
    client,
    user_headers,
    monkeypatch,
):
    from backend.app.routers import roteiros as roteiro_router

    primary = [[-35.0, -8.0], [-36.0, -9.0]]
    alternative = [[-35.0, -8.0], [-37.0, -10.0]]
    called_geometries = []

    async def route(*args):
        return {
            "distancia_km": 100,
            "duracao_minutos": 120,
            "geometria": primary,
            "rotas_alternativas": [
                {
                    "distancia_km": 110,
                    "duracao_minutos": 130,
                    "geometria": alternative,
                }
            ],
            "paradas": [],
            "altimetria": {},
        }

    async def elevation(*args):
        return {"disponivel": False}

    async def anp(_client, geometry):
        called_geometries.append(geometry)
        return {
            "postos_anp": [{"cnpj": f"rota-{len(called_geometries)}"}],
            "postos_anp_status": "disponivel",
        }

    monkeypatch.setattr(roteiro_router, "obter_rota_com_geometria", route)
    monkeypatch.setattr(roteiro_router, "obter_altimetria", elevation)
    monkeypatch.setattr(roteiro_router, "obter_postos_da_rota", anp)
    response = client.post(
        "/api/v1/roteiros/mapa-rota",
        headers=user_headers,
        json={
            "origem_latitude": -8,
            "origem_longitude": -35,
            "destino_latitude": -10,
            "destino_longitude": -37,
        },
    )

    assert response.status_code == 200
    assert called_geometries == [primary, alternative]
    assert response.json()["postos_anp"][0]["cnpj"] == "rota-1"
    assert (
        response.json()["rotas_alternativas"][0]["postos_anp"][0]["cnpj"]
        == "rota-2"
    )
