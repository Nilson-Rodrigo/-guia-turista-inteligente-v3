import html
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from ..schemas.despacho import ConteudoRoteiroDespacho
from .n8n_service import build_failure_event, post_webhook, send_dlq_event

logger = logging.getLogger(__name__)
_despachos: dict[str, dict[str, Any]] = {}


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def preparar_conteudo(
    roteiro: ConteudoRoteiroDespacho,
) -> dict[str, str]:
    highlights = "".join(
        f"<li>{html.escape(item)}</li>" for item in roteiro.atrativos
    )
    foods = "".join(
        f"<li>{html.escape(item)}</li>" for item in roteiro.gastronomia
    )
    content_html = (
        "<!doctype html><html><body>"
        f"<h1>Roteiro: {html.escape(roteiro.origem)} → "
        f"{html.escape(roteiro.destino)}</h1>"
        f"<p>Duração: {roteiro.dias_estadia} dia(s) · "
        f"Perfil: {html.escape(roteiro.estilo_viagem)}</p>"
        f"<p>{html.escape(roteiro.resumo_rota)}</p>"
        f"<p>Clima informado: {html.escape(roteiro.clima.temperatura)} · "
        f"{html.escape(roteiro.clima.sensacao)} · "
        f"{html.escape(roteiro.clima.vento)}</p>"
        f"<h2>Atrativos</h2><ul>{highlights}</ul>"
        f"<h2>Gastronomia</h2><ul>{foods}</ul>"
        "<p>Confirme condições e disponibilidade antes de viajar.</p>"
        "</body></html>"
    )
    content_text = "\n".join(
        [
            f"Roteiro: {roteiro.origem} → {roteiro.destino}",
            f"Duração: {roteiro.dias_estadia} dia(s)",
            f"Perfil: {roteiro.estilo_viagem}",
            roteiro.resumo_rota,
            f"Clima informado: {roteiro.clima.temperatura}; "
            f"{roteiro.clima.sensacao}; {roteiro.clima.vento}",
            "Atrativos: " + (", ".join(roteiro.atrativos) or "não informados"),
            "Gastronomia: "
            + (", ".join(roteiro.gastronomia) or "não informada"),
            "Confirme condições e disponibilidade antes de viajar.",
        ]
    )
    return {"html": content_html, "text": content_text}


def criar_despacho(
    despacho_id: str,
    user_id: str,
    canal: str,
    destinatario: str,
) -> dict[str, Any]:
    record = {
        "despacho_id": despacho_id,
        "user_id": user_id,
        "canal": canal,
        "destinatario": destinatario,
        "status": "solicitacao_recebida",
        "entrega_confirmada": False,
        "atualizado_em": _agora(),
    }
    _despachos[despacho_id] = record
    return record


def obter_estado(despacho_id: str, user_id: str) -> dict[str, Any] | None:
    record = _despachos.get(despacho_id)
    if not record or record["user_id"] != user_id:
        return None
    return {
        "despacho_id": record["despacho_id"],
        "status": record["status"],
        "entrega_confirmada": record["entrega_confirmada"],
        "atualizado_em": record["atualizado_em"],
    }


def atualizar_estado(
    despacho_id: str,
    status: str,
    entrega_confirmada: bool,
    provedor: str,
    confirmacao_id: str | None,
) -> bool:
    record = _despachos.get(despacho_id)
    if not record:
        return False
    if status == "entregue" and (
        not entrega_confirmada or not confirmacao_id
    ):
        return False
    if record["status"] in {"entregue", "falhou"}:
        return record["status"] == status
    if status == "entregue":
        record["entrega_confirmada"] = True
        record["confirmacao_id"] = confirmacao_id
        record["provedor"] = provedor
    record["status"] = status
    record["atualizado_em"] = _agora()
    return True


async def processar_despacho(
    despacho_id: str,
    correlation_id: str,
    payload: dict[str, Any],
) -> None:
    record = _despachos.get(despacho_id)
    if not record:
        return
    record["status"] = "processando"
    record["atualizado_em"] = _agora()
    try:
        result = await post_webhook(
            "dispatch",
            {**payload, "correlation_id": correlation_id},
        )
        if result.get("status") in {"falhou", "failed"}:
            raise RuntimeError("O workflow de despacho recusou a solicitação")
        # A webhook HTTP 2xx indicates acceptance, not confirmed delivery.
    except Exception as error:
        record["status"] = "falhou"
        record["atualizado_em"] = _agora()
        event = build_failure_event(
            "turismo-despachar-roteiro",
            error,
            correlation_id=correlation_id,
        )
        event["dispatch_id"] = despacho_id
        await send_dlq_event(event)
        logger.warning(
            "Dispatch processing failed (%s)",
            type(error).__name__,
        )
