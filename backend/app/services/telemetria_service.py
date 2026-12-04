from typing import Any

from ..core.circuit_breaker import providers_breakers
from ..services.storage_service import _read


def obter_resumo() -> dict[str, Any]:
    data = _read()
    return {
        "roteiros_gerados": int(data.get("total_roteiros", 0)),
        "status": "operacional",
        "circuitos": {
            name: breaker.state for name, breaker in providers_breakers.items()
        },
    }
