import logging
import re
import traceback
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

import httpx
from fastapi import BackgroundTasks

from ..core.config import get_settings

logger = logging.getLogger(__name__)
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
_PHONE = re.compile(r"(?<!\w)\+?\d[\d ()-]{7,}\d(?!\w)")
_SECRET = re.compile(
    r"(?i)\b(authorization|api[_-]?key|token|password|secret)"
    r"(\s*[:=]\s*)([^\s,;]+)"
)
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")
_WINDOWS_USER_PATH = re.compile(r"(?i)[A-Z]:\\Users\\[^\\\s]+")


def sanitize_diagnostic(value: str) -> str:
    value = _BEARER.sub("Bearer [REDACTED]", value)
    value = _SECRET.sub(r"\1\2[REDACTED]", value)
    value = _EMAIL.sub("[EMAIL]", value)
    value = _PHONE.sub("[PHONE]", value)
    return _WINDOWS_USER_PATH.sub("[LOCAL_PATH]", value)[:12000]


def build_failure_event(
    service: str,
    error: BaseException,
    correlation_id: str | None = None,
) -> dict[str, str]:
    trace = "".join(traceback.format_exception(error))
    try:
        correlation_id = str(UUID(correlation_id)) if correlation_id else str(uuid4())
    except ValueError:
        correlation_id = str(uuid4())
    return {
        "correlation_id": correlation_id,
        "service": service[:80],
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "error": sanitize_diagnostic(
            f"{type(error).__name__}: {error}"
        )[:2000],
        "stack_trace": sanitize_diagnostic(trace),
    }


def _webhook_url(kind: str) -> str:
    settings = get_settings()
    urls = {
        "dlq": settings.n8n_dlq_webhook_url,
        "dispatch": settings.n8n_dispatch_webhook_url,
        "climate": settings.n8n_climate_webhook_url,
    }
    return urls[kind].strip()


async def post_webhook(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    url = _webhook_url(kind)
    if not url:
        raise RuntimeError(f"Webhook n8n '{kind}' não configurado")
    token = settings.n8n_webhook_auth_token
    if not token or token.lower().startswith(
        ("replace_", "change_me", "your_")
    ):
        raise RuntimeError("Autenticação dos webhooks n8n não configurada")

    async with httpx.AsyncClient(timeout=httpx.Timeout(12.0)) as client:
        response = await client.post(
            url,
            json=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "X-Correlation-ID": str(payload.get("correlation_id", uuid4())),
            },
        )
        response.raise_for_status()
        if not response.content:
            return {}
        try:
            result = response.json()
        except ValueError:
            return {}
        return result if isinstance(result, dict) else {}


async def send_dlq_event(event: dict[str, str]) -> None:
    try:
        await post_webhook("dlq", event)
    except Exception as error:
        # A DLQ failure is logged locally; it must never enqueue itself again.
        logger.error(
            "DLQ webhook unavailable (%s)",
            type(error).__name__,
        )


def schedule_dlq(
    background_tasks: BackgroundTasks,
    service: str,
    error: BaseException,
) -> str:
    event = build_failure_event(service, error)
    background_tasks.add_task(send_dlq_event, event)
    return event["correlation_id"]
