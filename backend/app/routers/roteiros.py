from uuid import uuid4

import asyncio
import hashlib
import logging

import httpx
from fastapi import (
    Depends,
    APIRouter,
    BackgroundTasks,
    Header,
    HTTPException,
    Request,
    status,
)
from fastapi.responses import StreamingResponse

from ..core.concurrency import active_requests, request_lock
from ..core.config import get_settings
from ..core.session import get_session
from ..schemas.guia import GuiaStreamRequest
from ..schemas.mapa import MapaRotaResponse
from ..schemas.viagem_avancada import CustosRequest, CustosResponse, MapaRotaRequest
from ..schemas.roteiros import RoteiroRequest, RoteiroResponse
from ..schemas.despacho import SolicitarDespacho
from ..services.custos_service import calcular_custos
from ..services.altimetria_service import obter_altimetria
from ..services.gemini_service import gerar_guia_stream, selecionar_idioma
from ..services.clima_service import buscar_coordenadas, obter_clima
from ..services.rota_service import obter_percurso, obter_rota_com_geometria
from ..services.integracao_anp_service import obter_postos_da_rota
from ..services.storage_service import listar_roteiros, remover_roteiro, salvar_roteiro
from ..services.despacho_service import (
    criar_despacho,
    obter_estado,
    preparar_conteudo,
    processar_despacho,
)

from ..core.dependencies import obter_usuario, obter_http_client
from ..core.catalogo import catalogo, DESTINOS

router = APIRouter(
    dependencies=[Depends(obter_usuario)], prefix="/api/v1/roteiros", tags=["Roteiros"]
)


@router.post(
    "/custos", response_model=CustosResponse, summary="Calcula custos e rateio"
)
async def custos(payload: CustosRequest) -> CustosResponse:
    return CustosResponse(**calcular_custos(payload))


@router.post(
    "/mapa-rota",
    response_model=MapaRotaResponse,
    summary="Retorna geometria, relevo, paradas e postos ANP",
)
async def mapa_rota(
    payload: MapaRotaRequest,
    request: Request,
    client: httpx.AsyncClient = Depends(obter_http_client),
) -> MapaRotaResponse:

    client = request.app.state.http_client

    rota = await obter_rota_com_geometria(
        client,
        payload,
    )

    async def consultar_anp(geometria):

        try:
            resultado = await obter_postos_da_rota(
                client,
                geometria,
            )

            return {
                "postos_anp": resultado["postos_anp"],
                "postos_anp_status": resultado["postos_anp_status"],
            }

        except Exception:
            logging.getLogger(__name__).exception("Falha inesperada na integracao ANP")

            return {
                "postos_anp": [],
                "postos_anp_status": "indisponivel",
            }

    altimetria, resultado_anp = await asyncio.gather(
        obter_altimetria(
            client,
            rota["geometria"],
        ),
        consultar_anp(
            rota["geometria"],
        ),
    )

    rota["altimetria"] = altimetria
    rota.update(resultado_anp)

    for alternativa in rota.get("rotas_alternativas", []):

        resultado_alternativa = await consultar_anp(alternativa.get("geometria", []))

        alternativa.update(resultado_alternativa)

    return MapaRotaResponse(**rota)


@router.post("/stream-guia", summary="Gera o guia turístico por SSE")
async def stream_guia(
    payload: GuiaStreamRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    x_user_id: str | None = Header(default=None),
) -> StreamingResponse:
    if x_user_id and not get_session(x_user_id):
        raise HTTPException(status_code=401, detail="Sessão ausente ou expirada")

    async def eventos():
        idioma = selecionar_idioma(
            payload.idioma,
            request.headers.get("Accept-Language"),
        )
        async for evento in gerar_guia_stream(
            payload.destino,
            payload.dias_estadia,
            payload.estilo_viagem,
            get_settings().gemini_api_key,
            payload.clima_info,
            payload.atrativos,
            payload.gastronomia,
            idioma,
            payload.preferencias.model_dump(),
            [item.model_dump() for item in payload.historico],
            payload.pergunta,
            background_tasks,
        ):
            if await request.is_disconnected():
                break
            yield evento

    return StreamingResponse(
        eventos(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/planejar", response_model=RoteiroResponse, summary="Planeja um roteiro")
async def planejar_roteiro(
    payload: RoteiroRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    x_user_id: str | None = Header(default=None),
    client: httpx.AsyncClient = Depends(obter_http_client),
) -> RoteiroResponse:
    """Consulta geocodificação, clima e rota em estágios concorrentes."""
    if x_user_id and not get_session(x_user_id):
        raise HTTPException(status_code=401, detail="Sessão ausente ou expirada")
    request_key = hashlib.sha256(
        f"{x_user_id or 'anonymous'}:{payload.model_dump_json()}".encode()
    ).hexdigest()
    async with request_lock:
        if request_key in active_requests:
            raise HTTPException(
                status_code=409, detail="Planejamento já está em andamento"
            )
        active_requests.add(request_key)
    client: httpx.AsyncClient = request.app.state.http_client
    try:
        if await request.is_disconnected():
            raise HTTPException(499, "Cliente desconectado")
        origem, destino = await asyncio.gather(
            buscar_coordenadas(client, payload.origem_cidade, payload.origem_uf),
            buscar_coordenadas(client, payload.destino_cidade, payload.destino_uf),
        )
        if await request.is_disconnected():
            raise HTTPException(499, "Cliente desconectado")
        clima, percurso = await asyncio.gather(
            obter_clima(
                client,
                destino["latitude"],
                destino["longitude"],
                background_tasks,
                selecionar_idioma(None, request.headers.get("Accept-Language")),
            ),
            obter_percurso(client, origem, destino),
        )
        roteiro = RoteiroResponse(
            id=uuid4().hex,
            origem=f"{payload.origem_cidade} - {payload.origem_uf}",
            destino=f"{payload.destino_cidade} - {payload.destino_uf}",
            origem_coordenadas=[origem["latitude"], origem["longitude"]],
            destino_coordenadas=[destino["latitude"], destino["longitude"]],
            clima=clima,
            percurso=percurso,
            guia_status="provider-ready",
            dias_estadia=payload.dias_estadia,
            estilo_viagem=payload.estilo_viagem,
            atrativos=[
                {"id": str(i), "nome": n}
                for i, n in enumerate(
                    catalogo(payload.destino_cidade, payload.destino_uf).get(
                        "atrativos", []
                    )
                )
            ],
            gastronomia=catalogo(payload.destino_cidade, payload.destino_uf).get(
                "gastronomia", []
            ),
        )
        if await request.is_disconnected():
            raise HTTPException(499, "Cliente desconectado")
        if x_user_id:
            background_tasks.add_task(salvar_roteiro, x_user_id, roteiro.model_dump())
        return roteiro
    finally:
        async with request_lock:
            active_requests.discard(request_key)


@router.post(
    "/despachar",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Solicita o despacho transacional de um roteiro",
)
async def solicitar_despacho(
    payload: SolicitarDespacho,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(obter_usuario),
) -> dict[str, str | bool]:
    despacho_id = uuid4().hex
    correlation_id = str(uuid4())
    criar_despacho(
        despacho_id,
        user_id,
        payload.canal,
        payload.destinatario,
    )
    event = {
        "dispatch_id": despacho_id,
        "correlation_id": correlation_id,
        "channel": payload.canal,
        "recipient": payload.destinatario,
        "content": preparar_conteudo(payload.roteiro),
    }
    background_tasks.add_task(
        processar_despacho,
        despacho_id,
        correlation_id,
        event,
    )
    return {
        "despacho_id": despacho_id,
        "status": "solicitacao_recebida",
        "entrega_confirmada": False,
    }


@router.get("/despachos/{despacho_id}")
async def consultar_despacho(
    despacho_id: str,
    user_id: str = Depends(obter_usuario),
) -> dict:
    record = obter_estado(despacho_id, user_id)
    if not record:
        raise HTTPException(404, "Despacho não encontrado")
    return record


@router.get(
    "", response_model=list[RoteiroResponse], summary="Lista os roteiros do usuário"
)
async def listar_roteiros_usuario(
    x_user_id: str | None = Header(default=None),
) -> list[RoteiroResponse]:
    if not x_user_id or not get_session(x_user_id):
        raise HTTPException(status_code=401, detail="Sessão ausente ou expirada")
    return [RoteiroResponse(**item) for item in await listar_roteiros(x_user_id)]


@router.delete("/{roteiro_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deletar_roteiro(
    roteiro_id: str,
    x_user_id: str | None = Header(default=None),
) -> None:
    if not x_user_id or not get_session(x_user_id):
        raise HTTPException(status_code=401, detail="Sessão ausente ou expirada")
    deleted = await remover_roteiro(x_user_id, roteiro_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Roteiro não encontrado")


@router.get("/destinos")
async def destinos():
    return DESTINOS


@router.patch("/{roteiro_id}/visitas")
async def visitas(
    roteiro_id: str, payload: dict, user_id: str = Depends(obter_usuario)
):
    from ..services.storage_service import atualizar_visitas

    ids = payload.get("visitas", [])
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise HTTPException(422, "Lista de visitas inválida")
    result = await atualizar_visitas(user_id, roteiro_id, ids)
    if result is None:
        raise HTTPException(404, "Viagem não encontrada")
    return result


@router.post("/altimetria")
async def altimetria_extra(payload: dict, request: Request):
    points = payload.get("geometria", [])
    if (
        not isinstance(points, list)
        or len(points) > 100000
        or not all(
            isinstance(pt, list)
            and len(pt) == 2
            and all(isinstance(v, (int, float)) for v in pt)
            for pt in points
        )
    ):
        raise HTTPException(422, "Geometria inválida")
    return await obter_altimetria(request.app.state.http_client, points)
