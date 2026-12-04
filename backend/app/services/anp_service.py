
import math
import re
import unicodedata
from datetime import date, datetime
from typing import Any

import httpx

ANP_URL = "https://revendedoresapi.anp.gov.br/v1/combustivel"

PRIORIDADE_CLASSIFICACAO_OPERACIONAL = {
    "sem_alerta_identificado": 0,
    "com_alerta": 1,
    "nao_recomendado": 3,
}
PRIORIDADE_CLASSIFICACAO_DESCONHECIDA = 2

_REGRAS_TEXTO_OPERACIONAL = (
    (
        "posto_desativado",
        "A observação informa que o posto está desativado.",
        re.compile(r"\b(?P<estado>desativad[oa]s?)\b"),
        True,
    ),
    (
        "posto_fechado",
        (
            "A observação indica que o posto está fechado; "
            "não confirma caráter definitivo."
        ),
        re.compile(r"\b(?P<estado>fechad[oa]s?)\b"),
        True,
    ),
    (
        "sem_funcionamento_no_endereco",
        "A observação informa que o estabelecimento não funciona no endereço.",
        re.compile(
            r"\bnao\s+(?:funciona|opera|atende)\b"
            r"[^.!?;]{0,80}\b(?:endereco|local)\b"
        ),
        True,
    ),
    (
        "outro_estabelecimento_no_local",
        "A observação informa que outro estabelecimento funciona no local.",
        re.compile(
            r"\boutro\s+(?:posto|estabelecimento)\b"
            r"[^.!?;]{0,80}\b(?:funciona|opera)\b"
            r"[^.!?;]{0,40}\b(?:local|endereco)\b"
        ),
        True,
    ),
    (
        "divergencia_localizacao",
        "A observação aponta divergência de endereço ou localização.",
        re.compile(
            r"\b(?:divergencia|divergente|incompativel)\b"
            r"[^.!?;]{0,50}\b(?:localizacao|endereco|coordenadas|local)\b"
            r"|\b(?:localizacao|endereco|coordenadas|local)\b"
            r"[^.!?;]{0,50}\b(?:divergencia|divergente|incompativel)\b"
        ),
        False,
    ),
    (
        "interdicao_explicita",
        "A informação textual indica interdição do estabelecimento.",
        re.compile(
            r"\b(?P<estado>interditad[oa]s?|interdicao)\b"
        ),
        True,
    ),
)

_PADRAO_HISTORICO = re.compile(
    r"\b(?:historicamente|anteriormente|no passado|ja esteve|"
    r"esteve|estava|ficou|em\s+(?:19|20)\d{2}|"
    r"reabert[oa]s?|reabriu|retomou(?:\s+as)?\s+atividades|"
    r"atualmente\s+(?:funciona|funcionando|opera|operando|"
    r"esta funcionando|esta em funcionamento|abert[oa])|"
    r"(?:esta\s+)?funcionando atualmente|"
    r"em funcionamento atualmente)\b"
)
_PADRAO_CONTRASTE = re.compile(
    r",\s*(?:mas|porem|contudo|entretanto|todavia)\b"
    r"|\b(?:mas|porem|contudo|entretanto|todavia)\b"
)
_PADRAO_SUJEITO_ESTADO = re.compile(
    r"\b(?:(?P<outro>outro|outra)\s+"
    r"(?:posto|estabelecimento)|"
    r"(?P<estabelecimento>posto|estabelecimento)|"
    r"(?P<equipamento>bomba|bombas|equipamento|equipamentos|"
    r"tanque|tanques|maquina|maquinas|dispositivo|dispositivos))\b"
)
_PADRAO_INTERDICAO_DO_ESTABELECIMENTO = re.compile(
    r"\s+(?:do|ao)\s+(?:posto|estabelecimento)\b"
)


def _normalizar_texto(texto: str) -> str:
    return (
        unicodedata.normalize("NFKD", texto)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )


def _extrair_textos(valor: Any) -> list[str]:
    if isinstance(valor, str):
        return [valor] if valor.strip() else []

    if isinstance(valor, dict):
        return [
            texto
            for item in valor.values()
            for texto in _extrair_textos(item)
        ]

    if isinstance(valor, (list, tuple, set)):
        return [
            texto
            for item in valor
            for texto in _extrair_textos(item)
        ]

    return []


def _negacao_precede(texto: str, inicio: int) -> bool:
    prefixo = texto[max(0, inicio - 90):inicio]

    return bool(
        re.search(
            r"\b(?:nao|nunca)\b(?:\s+\w+){0,5}\s*$"
            r"|\bsem\b(?:\s+\w+){0,5}\s*$"
            r"|\b(?:nao ha|nao existem|sem)\s+"
            r"(?:indicios|evidencias|registros|constatacao)\s+de\b"
            r"[^.!?;]*$"
            r"|\bnao\s+(?:foi|foram)\s+"
            r"(?:constatado|observado|identificado|verificado|confirmado)\b"
            r"[^.!?;]*$",
            prefixo,
        )
    )


def _texto_historico(texto: str) -> bool:
    return bool(_PADRAO_HISTORICO.search(texto))


def _contexto_alerta(texto: str, inicio: int, fim: int) -> str:
    contexto_inicio = 0
    contexto_fim = len(texto)

    for separador in _PADRAO_CONTRASTE.finditer(texto):
        if separador.end() <= inicio:
            contexto_inicio = separador.end()
        elif separador.start() >= fim:
            contexto_fim = separador.start()
            break

    return texto[contexto_inicio:contexto_fim]


def _estado_refere_estabelecimento(
    texto: str,
    inicio: int,
    fim: int,
    codigo: str,
) -> bool:
    prefixo = texto[max(0, inicio - 100):inicio]
    sujeitos = list(_PADRAO_SUJEITO_ESTADO.finditer(prefixo))

    if sujeitos:
        sujeito = sujeitos[-1]
        if sujeito.group("outro") or sujeito.group("equipamento"):
            return False
        if sujeito.group("estabelecimento"):
            return True

    if codigo == "interdicao_explicita":
        return bool(
            _PADRAO_INTERDICAO_DO_ESTABELECIMENTO.match(texto[fim:])
        )

    return False


def _estado_inadimplencia_pmqc(valor: Any) -> str:
    if isinstance(valor, bool):
        return "registrada" if valor else "sem_registros"

    if isinstance(valor, str):
        texto = _normalizar_texto(valor).strip()
        sem_registro = {
            "sem registro",
            "sem registros",
            "sem inadimplencia",
            "nao inadimplente",
        }
        if re.search(
            r"\b(?:nao|sem)\b[^.!?;]{0,30}\binadimpl",
            texto,
        ):
            return "sem_registros"
        if re.search(
            r"\binadimpl\w*\b[^.!?;]{0,40}"
            r"\b(?:nao|nunca|sem)\s+"
            r"(?:registrad[oa]s?|constatad[oa]s?|"
            r"identificad[oa]s?|confirmad[oa]s?|existente|ativa)\b",
            texto,
        ):
            return "sem_registros"
        if texto in sem_registro:
            return "sem_registros"
        afirmacao = re.search(
            r"\binadimpl\w*\b[^.!?;]{0,40}"
            r"\b(?:registrad[oa]s?|constatad[oa]s?|"
            r"identificad[oa]s?|confirmad[oa]s?|existente|ativa)\b",
            texto,
        )
        if afirmacao and _negacao_precede(texto, afirmacao.start()):
            return "sem_registros"
        if afirmacao:
            return "registrada"
        return "inconclusiva"

    if isinstance(valor, (list, tuple, set)) and not valor:
        return "sem_registros"
    if isinstance(valor, dict) and not valor:
        return "inconclusiva"
    if isinstance(valor, (dict, list, tuple, set)):
        estados = [
            _estado_inadimplencia_pmqc(item)
            for item in _extrair_textos(valor)
        ]
        if "registrada" in estados:
            return "registrada"
        if estados and all(estado == "sem_registros" for estado in estados):
            return "sem_registros"

    return "inconclusiva"


def _inicio_estado(correspondencia: re.Match) -> int:
    try:
        return correspondencia.start("estado")
    except IndexError:
        return correspondencia.start()


def classificar_posto_operacional(posto: dict) -> dict:
    alertas = []
    criterios = []
    textos = (
        ("observacao_anp", posto.get("observacao")),
        ("status_sigaf", posto.get("statusSIGAF")),
    )

    for origem, valor in textos:
        for texto_original in _extrair_textos(valor):
            texto = _normalizar_texto(texto_original)

            for codigo, descricao, padrao, impeditivo in (
                _REGRAS_TEXTO_OPERACIONAL
            ):
                for frase in re.split(r"(?<=[.!?;])\s+|\n+", texto):
                    for correspondencia in padrao.finditer(frase):
                        inicio_estado = _inicio_estado(correspondencia)
                        if codigo in {
                            "posto_desativado",
                            "posto_fechado",
                            "sem_funcionamento_no_endereco",
                            "interdicao_explicita",
                        } and not _estado_refere_estabelecimento(
                            frase,
                            inicio_estado,
                            correspondencia.end(),
                            codigo,
                        ):
                            continue

                        if _negacao_precede(
                            frase,
                            inicio_estado,
                        ):
                            continue

                        contexto = _contexto_alerta(
                            frase,
                            correspondencia.start(),
                            correspondencia.end(),
                        )
                        alertas.append({
                            "codigo": codigo,
                            "descricao": descricao,
                            "origem": origem,
                            "historico": _texto_historico(contexto),
                            "impeditivo": impeditivo,
                        })
                        criterios.append(origem)

    status_inadimplencia_pmqc = (
        _estado_inadimplencia_pmqc(posto["inadimplenciaPMQC"])
        if "inadimplenciaPMQC" in posto
        else "campo_ausente"
    )
    inadimplencia_registrada = (
        status_inadimplencia_pmqc == "registrada"
    )

    if inadimplencia_registrada:
        alertas.append({
            "codigo": "inadimplencia_pmqc_registrada",
            "descricao": (
                "A resposta da ANP contém registro de inadimplência PMQC; "
                "isso não comprova qualidade ou não conformidade do combustível."
            ),
            "origem": "inadimplencia_pmqc",
            "historico": False,
            "impeditivo": False,
        })
        criterios.append("inadimplencia_pmqc")

    validacao_textos = _extrair_textos(posto.get("validacao"))
    posicao_nao_validada = any(
        re.search(
            r"\b(?:posicao|localizacao)\b[^.!?;]{0,50}"
            r"\bnao\s+(?:foi\s+)?validad[oa]\b"
            r"|\bnao\s+(?:foi\s+)?validad[oa]\b",
            _normalizar_texto(texto),
        )
        for texto in validacao_textos
    )

    if posicao_nao_validada:
        alertas.append({
            "codigo": "posicao_geografica_nao_validada",
            "descricao": (
                "A ANP informa que a posição geográfica não foi validada; "
                "isso é um alerta de localização, não de qualidade do combustível."
            ),
            "origem": "validacao_geografica",
            "historico": False,
            "impeditivo": False,
        })
        criterios.append("validacao_geografica")

    alertas_unicos = {}
    for alerta in alertas:
        chave = (alerta["codigo"], alerta["origem"])
        anterior = alertas_unicos.get(chave)
        if anterior is None or (
            anterior["historico"] and not alerta["historico"]
        ):
            alertas_unicos[chave] = alerta

    alertas = list(alertas_unicos.values())
    existe_impeditivo_atual = any(
        alerta["impeditivo"] and not alerta["historico"]
        for alerta in alertas
    )

    if existe_impeditivo_atual:
        classificacao = "nao_recomendado"
    elif alertas:
        classificacao = "com_alerta"
    else:
        classificacao = "sem_alerta_identificado"

    if "situacaoConstatada" in posto:
        criterios.append(
            "codigo_situacao_preservado_sem_interpretacao_automatica"
        )

    if not criterios:
        criterios.append("nenhum_alerta_textual_identificado")

    observacao_historica = any(
        _texto_historico(_normalizar_texto(texto))
        for texto in _extrair_textos(posto.get("observacao"))
    )

    limitacoes = [
        "A ausência de alertas identificados não confirma regularidade, "
        "qualidade ou disponibilidade atuais.",
        "A classificação considera somente campos e textos retornados pela ANP; "
        "observações podem não representar a situação em tempo real.",
    ]

    return {
        "classificacao_operacional": classificacao,
        "recomendado_para_abastecimento": (
            False if classificacao == "nao_recomendado" else None
        ),
        "alertas_identificados": alertas,
        "informacao_avaliacao": limitacoes,
        "criterios_classificacao": list(dict.fromkeys(criterios)),
        "observacao_historica": (
            observacao_historica
            or any(alerta["historico"] for alerta in alertas)
        ),
        "inadimplencia_pmqc_registrada": inadimplencia_registrada,
        "status_inadimplencia_pmqc": status_inadimplencia_pmqc,
    }


def chave_ordenacao_posto(posto: dict) -> tuple:
    classificacao = posto.get("classificacao_operacional")
    prioridade = PRIORIDADE_CLASSIFICACAO_OPERACIONAL.get(
        classificacao,
        PRIORIDADE_CLASSIFICACAO_DESCONHECIDA,
    )

    pontuacao = (posto.get("avaliacao") or {}).get("pontuacao", 0)
    try:
        pontuacao = float(pontuacao)
    except (TypeError, ValueError):
        pontuacao = 0.0
    if not math.isfinite(pontuacao):
        pontuacao = 0.0

    distancia = posto.get("distancia_rota_km")
    try:
        distancia = float(distancia) if distancia is not None else math.inf
    except (TypeError, ValueError):
        distancia = math.inf
    if not math.isfinite(distancia):
        distancia = math.inf

    return (
        prioridade,
        -pontuacao,
        distancia,
        str(posto.get("cnpj") or ""),
    )


def calcular_tempo_autorizacao(
    data_publicacao: str,
) -> int | None:
    try:
        inicio = datetime.strptime(
            data_publicacao, "%d/%m/%Y"
        ).date()

        hoje = date.today()

        if inicio > hoje:
            return None

        anos = hoje.year - inicio.year

        if (hoje.month, hoje.day) < (inicio.month, inicio.day):
            anos -= 1

        return anos

    except (ValueError, TypeError):
        return None

def converter_coordenada(valor: Any) -> float | None:
    try:
        return float(str(valor).replace(",", "."))
    except (ValueError, TypeError):
        return None

def avaliar_posto(posto: dict) -> dict:
    anos = calcular_tempo_autorizacao(
        posto.get("dataPublicacao", "")
    )

    pontuacao = 0

    if posto.get("autorizacao"):
        pontuacao += 40

    if anos is not None:
        pontuacao += min(anos * 4, 40)

    if posto.get("produtos"):
        pontuacao += 20

    return {
        "pontuacao": pontuacao,
        "criterio": "Indice cadastral calculado pelo sistema",
        "nota_oficial_anp": False,
    }

def normalizar_posto(posto: dict) -> dict:
    latitude = converter_coordenada(
        posto.get("latitude")
    )

    longitude = converter_coordenada(
        posto.get("longitude")
    )

    coordenadas_disponiveis = (
        latitude is not None
        and longitude is not None
        and -90 <= latitude <= 90
        and -180 <= longitude <= 180
        and (latitude, longitude) != (0, 0)
    )

    return {
        "cnpj": posto.get("cnpj"),
        "razao_social": posto.get("razaoSocial"),
        "autorizacao": posto.get("autorizacao"),
        "data_autorizacao": posto.get("dataPublicacao"),
        "tempo_autorizacao_anos": calcular_tempo_autorizacao(
            posto.get("dataPublicacao", "")
        ),
        "endereco": posto.get("endereco"),
        "bairro": posto.get("bairro"),
        "municipio": posto.get("municipio"),
        "uf": posto.get("uf"),
        "bandeira": posto.get("distribuidora"),
        "latitude": latitude if coordenadas_disponiveis else None,
        "longitude": longitude if coordenadas_disponiveis else None,
        "coordenadas_disponiveis": coordenadas_disponiveis,
        "validacao_geografica": posto.get("validacao"),
        "combustiveis": [
            item.get("produto")
            for item in (posto.get("produtos") or [])
            if item.get("produto")
        ],
        "codigo_situacao_regulatoria": posto.get(
            "situacaoConstatada"
        ),
        "situacao_regulatoria": posto.get("situacaoConstatada"),
        "situacao_regulatoria_presente": (
            "situacaoConstatada" in posto
        ),
        "observacao_anp": posto.get("observacao"),
        "observacao_anp_presente": "observacao" in posto,
        "status_sigaf": posto.get("statusSIGAF"),
        "status_sigaf_presente": "statusSIGAF" in posto,
        "inadimplencia_pmqc": posto.get("inadimplenciaPMQC"),
        "inadimplencia_pmqc_presente": (
            "inadimplenciaPMQC" in posto
        ),
        **classificar_posto_operacional(posto),
        "avaliacao": avaliar_posto(posto),
        "fonte": "ANP",
    }

def extrair_registros(dados: Any) -> list[dict]:
    if isinstance(dados, list):
        return [
            item
            for item in dados
            if isinstance(item, dict) and "cnpj" in item
        ]

    if isinstance(dados, dict):
        for valor in dados.values():
            registros = extrair_registros(valor)

            if registros:
                return registros

    return []

async def consultar_postos_anp(
    client: httpx.AsyncClient,
    uf: str,
    municipio: str | None = None,
) -> list[dict]:

    postos = {}
    pagina = 1

    while True:
        parametros = {
            "uf": uf.strip().upper(),
            "numeropagina": pagina,
        }

        if municipio and municipio.strip():
            parametros["municipio"] = municipio.strip().upper()

        resposta = await client.get(
            ANP_URL,
            params=parametros,
            timeout=60.0,
        )

        resposta.raise_for_status()
        dados = resposta.json()

        if isinstance(dados, dict) and dados.get("succeeded") is False:
            raise ValueError("Consulta ANP sem sucesso")

        for registro in extrair_registros(dados):
            posto = normalizar_posto(registro)

            if posto["cnpj"]:
                postos[posto["cnpj"]] = posto

        paginacao = (
            dados.get("searchPageFilter", {})
            if isinstance(dados, dict)
            else {}
        )

        total_paginas = int(
            paginacao.get("totalPagina") or 1
        )

        if pagina >= total_paginas:
            break

        pagina += 1

    return sorted(
        postos.values(),
        key=chave_ordenacao_posto,
    )