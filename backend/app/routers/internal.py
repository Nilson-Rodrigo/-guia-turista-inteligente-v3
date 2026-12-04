import hmac
from time import monotonic
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Request,
    status,
)

from ..core.concurrency import active_requests
from ..core.config import get_settings
from ..core.support_auth import exigir_chave_suporte
from ..schemas.despacho import AtualizacaoDespacho, ConfirmacaoEntrega
from ..services.despacho_service import atualizar_estado
from ..services.n8n_service import build_failure_event, send_dlq_event
from ..services.telemetria_service import obter_resumo
from ..core.circuit_breaker import providers_breakers

router = APIRouter(
    prefix="/api/v1/internal",
    tags=["Suporte interno"],
    dependencies=[Depends(exigir_chave_suporte)],
)


@router.get("/status")
async def status_interno(request: Request) -> dict:
    return {
        "status": "ready" if getattr(request.app.state, "ready", False) else "starting",
        "servicos": {
            nome: breaker.state for nome, breaker in providers_breakers.items()
        },
    }


@router.get("/uptime")
async def uptime(request: Request) -> dict[str, int]:
    started = getattr(request.app.state, "started_monotonic", monotonic())
    return {"uptime_seconds": max(0, int(monotonic() - started))}


@router.get("/telemetria")
async def telemetria_interna() -> dict:
    resumo = obter_resumo()
    resumo["conexoes_ativas"] = len(active_requests)
    return resumo


@router.post("/testardlq", status_code=status.HTTP_202_ACCEPTED)
async def testar_dlq(background_tasks: BackgroundTasks) -> dict[str, str]:
    correlation_id = str(uuid4())
    event = build_failure_event(
        "teste-controlado-dlq",
        RuntimeError("Teste controlado autorizado"),
        correlation_id=correlation_id,
    )
    background_tasks.add_task(send_dlq_event, event)
    return {
        "correlation_id": correlation_id,
        "status": "solicitacao_recebida",
    }


@router.post("/despachos/{despacho_id}/status")
async def atualizar_status_despacho(
    despacho_id: str,
    payload: AtualizacaoDespacho,
) -> dict[str, str | bool]:
    atualizado = atualizar_estado(
        despacho_id,
        payload.status,
        False,
        payload.provedor,
        None,
    )
    if not atualizado:
        raise HTTPException(
            status_code=404,
            detail="Despacho inexistente ou confirmação inválida",
        )
    return {
        "despacho_id": despacho_id,
        "status": payload.status,
        "entrega_confirmada": False,
    }


@router.post("/despachos/{despacho_id}/entrega")
async def confirmar_entrega_despacho(
    despacho_id: str,
    payload: ConfirmacaoEntrega,
    x_delivery_receipt_key: str | None = Header(default=None),
) -> dict[str, str | bool]:
    expected = get_settings().delivery_receipt_key
    if (
        len(expected) < 32
        or expected.lower().startswith(("replace_", "change_me", "your_"))
    ):
        raise HTTPException(
            status_code=503,
            detail="Confirmação de entrega não configurada",
        )
    if (
        not x_delivery_receipt_key
        or not hmac.compare_digest(x_delivery_receipt_key, expected)
    ):
        raise HTTPException(status_code=401, detail="Recibo não autorizado")

    atualizado = atualizar_estado(
        despacho_id,
        "entregue",
        True,
        payload.provedor,
        payload.confirmacao_id,
    )
    if not atualizado:
        raise HTTPException(404, "Despacho inexistente ou já finalizado")
    return {
        "despacho_id": despacho_id,
        "status": "entregue",
        "entrega_confirmada": True,
    }
