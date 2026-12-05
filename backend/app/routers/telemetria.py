from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from ..core.concurrency import active_requests
from ..core.support_auth import exigir_chave_suporte
from ..services.telemetria_service import obter_resumo

router = APIRouter(
    prefix="/api/v1/telemetria",
    tags=["Telemetria"],
    dependencies=[Depends(exigir_chave_suporte)],
)


@router.get("/resumo")
async def resumo_telemetria() -> dict:
    return {
        **obter_resumo(),
        "conexoes_ativas": len(active_requests),
    }


@router.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
async def metrics() -> str:
    resumo = obter_resumo()
    total = resumo["roteiros_gerados"]
    lines = [
        "# HELP guia_roteiros_gerados Total de roteiros persistidos.",
        "# TYPE guia_roteiros_gerados gauge",
        f"guia_roteiros_gerados {total}",
    ]
    for name, state in resumo["circuitos"].items():
        lines.extend([
            f"# TYPE guia_circuit_breaker_{name} gauge",
            f"guia_circuit_breaker_{name} {1 if state == 'open' else 0}",
        ])
    return "\n".join(lines) + "\n"
