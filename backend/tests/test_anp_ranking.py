from datetime import date, timedelta

import pytest

from backend.app.services.anp_service import (
    chave_ordenacao_posto,
    normalizar_posto,
)
from backend.app.services.postos_rota_service import (
    filtrar_postos_proximos,
)


def registro_anp(**alteracoes):
    registro = {
        "cnpj": "12345678000190",
        "razaoSocial": "Posto de Teste",
        "autorizacao": "ANP-123",
        "dataPublicacao": "01/01/2000",
        "endereco": "Avenida Central, 10",
        "bairro": "Centro",
        "municipio": "Teresina",
        "uf": "PI",
        "produtos": [{"produto": "Gasolina C"}],
        "latitude": "-5.08",
        "longitude": "-42.80",
        "validacao": "Posição Geográfica Validada",
        "situacaoConstatada": 200,
        "observacao": "",
        "statusSIGAF": "",
        "inadimplenciaPMQC": [],
    }
    registro.update(alteracoes)
    return registro


def test_pontuacao_cadastral_maxima_continua_100():
    posto = normalizar_posto(registro_anp())

    assert posto["avaliacao"]["pontuacao"] == 100
    assert posto["avaliacao"]["nota_oficial_anp"] is False
    assert "calculado pelo sistema" in posto["avaliacao"]["criterio"]


def test_autorizacao_ausente_nao_recebe_pontos():
    registro = registro_anp(autorizacao=None)

    assert normalizar_posto(registro)["avaliacao"]["pontuacao"] == 60


@pytest.mark.parametrize("data_publicacao", ["31/02/2020", "data inválida"])
def test_data_invalida_nao_recebe_pontos_por_tempo(data_publicacao):
    posto = normalizar_posto(
        registro_anp(dataPublicacao=data_publicacao)
    )

    assert posto["tempo_autorizacao_anos"] is None
    assert posto["avaliacao"]["pontuacao"] == 60


def test_data_futura_nao_recebe_pontos_por_tempo():
    data_futura = date.today() + timedelta(days=365)
    posto = normalizar_posto(
        registro_anp(
            dataPublicacao=data_futura.strftime("%d/%m/%Y")
        )
    )

    assert posto["tempo_autorizacao_anos"] is None
    assert posto["avaliacao"]["pontuacao"] == 60


@pytest.mark.parametrize("produtos", [None, []])
def test_produtos_ausentes_nao_recebem_pontos(produtos):
    posto = normalizar_posto(registro_anp(produtos=produtos))

    assert posto["combustiveis"] == []
    assert posto["avaliacao"]["pontuacao"] == 80


def test_codigo_200_sem_observacao_nao_significa_regularidade():
    posto = normalizar_posto(
        registro_anp(situacaoConstatada=200, observacao="")
    )

    assert posto["codigo_situacao_regulatoria"] == 200
    assert posto["classificacao_operacional"] == "sem_alerta_identificado"
    assert posto["recomendado_para_abastecimento"] is None


@pytest.mark.parametrize("codigo", [9876, "SIGAF-SEM-TABELA"])
def test_codigo_desconhecido_nao_e_interpretado_como_irregular(codigo):
    posto = normalizar_posto(
        registro_anp(
            situacaoConstatada=codigo,
            observacao="",
            statusSIGAF="",
        )
    )

    assert posto["codigo_situacao_regulatoria"] == codigo
    assert posto["classificacao_operacional"] == "sem_alerta_identificado"


def test_situacao_regulatoria_ausente_fica_identificada():
    registro = registro_anp()
    registro.pop("situacaoConstatada")
    posto = normalizar_posto(registro)

    assert posto["situacao_regulatoria_presente"] is False
    assert posto["codigo_situacao_regulatoria"] is None
    assert posto["classificacao_operacional"] == "sem_alerta_identificado"


@pytest.mark.parametrize(
    ("observacao", "codigo_alerta"),
    [
        (
            "Posto desativado. Há indícios de que houve posto no local.",
            "posto_desativado",
        ),
        (
            "O posto está fechado. Aparentemente ainda não iniciou atividades.",
            "posto_fechado",
        ),
        (
            "O estabelecimento não funciona no endereço informado.",
            "sem_funcionamento_no_endereco",
        ),
    ],
)
def test_evidencias_operacionais_impedem_recomendacao(
    observacao,
    codigo_alerta,
):
    posto = normalizar_posto(registro_anp(observacao=observacao))

    assert posto["classificacao_operacional"] == "nao_recomendado"
    assert posto["recomendado_para_abastecimento"] is False
    assert codigo_alerta in {
        alerta["codigo"]
        for alerta in posto["alertas_identificados"]
    }
    assert posto["observacao_anp"] == observacao


def test_divergencia_de_localizacao_gera_alerta_sem_concluir_desativacao():
    posto = normalizar_posto(
        registro_anp(
            observacao="Endereço cadastrado divergente da localização observada."
        )
    )

    assert posto["classificacao_operacional"] == "com_alerta"
    assert posto["recomendado_para_abastecimento"] is None
    assert any(
        alerta["codigo"] == "divergencia_localizacao"
        for alerta in posto["alertas_identificados"]
    )


def test_interdicao_explicita_em_status_sigaf_e_impeditiva():
    posto = normalizar_posto(
        registro_anp(statusSIGAF="Estabelecimento interditado")
    )

    assert posto["classificacao_operacional"] == "nao_recomendado"
    assert any(
        alerta["codigo"] == "interdicao_explicita"
        for alerta in posto["alertas_identificados"]
    )


def test_referencia_pmqc_sem_evidencia_nao_confirma_inadimplencia():
    posto = normalizar_posto(
        registro_anp(inadimplenciaPMQC=[{"referencia": "PMQC-1"}])
    )

    assert posto["inadimplencia_pmqc"] == [{"referencia": "PMQC-1"}]
    assert posto["inadimplencia_pmqc_registrada"] is False
    assert posto["status_inadimplencia_pmqc"] == "inconclusiva"
    assert posto["classificacao_operacional"] == "sem_alerta_identificado"


@pytest.mark.parametrize(
    ("valor", "status"),
    [
        (None, "inconclusiva"),
        ([], "sem_registros"),
        ("", "inconclusiva"),
        ("sem inadimplência", "sem_registros"),
        ("não inadimplente", "sem_registros"),
        ("PMQC-UNKNOWN", "inconclusiva"),
        (1, "inconclusiva"),
        ({}, "inconclusiva"),
        ({"metadata": "mensagem desconhecida"}, "inconclusiva"),
        ({"referencia": "PMQC-1"}, "inconclusiva"),
        (
            {"descricao": "Inadimplência PMQC registrada"},
            "registrada",
        ),
        (
            {"descricao": "Inadimplência não registrada"},
            "sem_registros",
        ),
        (True, "registrada"),
        (False, "sem_registros"),
    ],
)
def test_estado_pmqc_distingue_evidencia_ausencia_e_incerteza(
    valor,
    status,
):
    posto = normalizar_posto(registro_anp(inadimplenciaPMQC=valor))

    registrada = status == "registrada"
    assert posto["status_inadimplencia_pmqc"] == status
    assert posto["inadimplencia_pmqc_registrada"] is registrada
    assert (
        posto["classificacao_operacional"]
        == ("com_alerta" if registrada else "sem_alerta_identificado")
    )


def test_texto_pmqc_explicitamente_inadimplente_gera_alerta():
    posto = normalizar_posto(
        registro_anp(inadimplenciaPMQC="Inadimplência PMQC registrada")
    )

    assert posto["inadimplencia_pmqc_registrada"] is True
    assert posto["status_inadimplencia_pmqc"] == "registrada"
    assert posto["classificacao_operacional"] == "com_alerta"


def test_campo_pmqc_ausente_e_diferenciado_de_lista_vazia():
    registro = registro_anp()
    registro.pop("inadimplenciaPMQC")
    posto = normalizar_posto(registro)

    assert posto["inadimplencia_pmqc_presente"] is False
    assert posto["inadimplencia_pmqc"] is None
    assert posto["status_inadimplencia_pmqc"] == "campo_ausente"


def test_lista_pmqc_vazia_indica_ausencia_de_registros():
    posto = normalizar_posto(registro_anp(inadimplenciaPMQC=[]))

    assert posto["inadimplencia_pmqc_presente"] is True
    assert posto["status_inadimplencia_pmqc"] == "sem_registros"


def test_observacao_negada_nao_gera_alerta_operacional():
    posto = normalizar_posto(
        registro_anp(
            observacao=(
                "Não há indícios de posto desativado; "
                "o posto funciona normalmente no endereço."
            )
        )
    )

    assert posto["classificacao_operacional"] == "sem_alerta_identificado"
    assert posto["alertas_identificados"] == []


def test_observacao_historica_nao_e_apresentada_como_status_atual():
    posto = normalizar_posto(
        registro_anp(
            observacao=(
                "O posto esteve fechado em 2020, mas foi reaberto "
                "e atualmente funciona."
            )
        )
    )

    assert posto["classificacao_operacional"] == "com_alerta"
    assert posto["observacao_historica"] is True
    assert all(
        alerta["historico"]
        for alerta in posto["alertas_identificados"]
        if alerta["codigo"] == "posto_fechado"
    )


@pytest.mark.parametrize(
    ("observacao", "codigo"),
    [
        ("Posto fechado desde 2020", "posto_fechado"),
        ("Posto desativado desde 2021", "posto_desativado"),
        ("Posto interditado desde 2022", "interdicao_explicita"),
    ],
)
def test_desde_ano_nao_transformar_estado_atual_em_historico(
    observacao,
    codigo,
):
    posto = normalizar_posto(registro_anp(observacao=observacao))

    assert posto["classificacao_operacional"] == "nao_recomendado"
    assert posto["observacao_historica"] is False
    alerta = next(
        alerta
        for alerta in posto["alertas_identificados"]
        if alerta["codigo"] == codigo
    )
    assert alerta["historico"] is False


def test_negacao_direta_de_fechamento_nao_gera_alerta():
    posto = normalizar_posto(
        registro_anp(observacao="O posto não está fechado.")
    )

    assert posto["classificacao_operacional"] == "sem_alerta_identificado"
    assert posto["alertas_identificados"] == []


def test_fechamento_para_reforma_nao_afirma_fechamento_definitivo():
    posto = normalizar_posto(
        registro_anp(observacao="O posto está fechado para reforma.")
    )

    assert posto["classificacao_operacional"] == "nao_recomendado"
    alerta = next(
        alerta
        for alerta in posto["alertas_identificados"]
        if alerta["codigo"] == "posto_fechado"
    )
    assert "não confirma caráter definitivo" in alerta["descricao"]


def test_bomba_fechada_nao_classifica_o_posto_como_fechado():
    posto = normalizar_posto(
        registro_anp(
            observacao=(
                "O posto está funcionando, mas possui uma bomba fechada."
            )
        )
    )

    assert posto["classificacao_operacional"] == "sem_alerta_identificado"
    assert posto["alertas_identificados"] == []


def test_reabertura_nao_anula_fechamento_atual_explicito():
    posto = normalizar_posto(
        registro_anp(
            observacao=(
                "O posto foi reaberto, mas atualmente está fechado."
            )
        )
    )

    assert posto["classificacao_operacional"] == "nao_recomendado"
    alerta = next(
        alerta
        for alerta in posto["alertas_identificados"]
        if alerta["codigo"] == "posto_fechado"
    )
    assert alerta["historico"] is False


def test_fechamento_de_outro_posto_nao_classifica_o_posto_consultado():
    posto = normalizar_posto(
        registro_anp(
            observacao=(
                "O posto funciona, mas outro posto está fechado."
            )
        )
    )

    assert posto["classificacao_operacional"] == "sem_alerta_identificado"
    assert posto["alertas_identificados"] == []


def test_posicao_geografica_nao_validada_gera_alerta_de_localizacao():
    posto = normalizar_posto(
        registro_anp(validacao="Posição Geográfica não validada")
    )

    assert posto["classificacao_operacional"] == "com_alerta"
    assert any(
        alerta["codigo"] == "posicao_geografica_nao_validada"
        for alerta in posto["alertas_identificados"]
    )
    assert "qualidade do combustível" in next(
        alerta["descricao"]
        for alerta in posto["alertas_identificados"]
        if alerta["codigo"] == "posicao_geografica_nao_validada"
    )


def test_normalizacao_preserva_campos_originais_e_presenca():
    registro = registro_anp(
        situacaoConstatada=400,
        observacao="Posto desativado.",
        statusSIGAF="",
        inadimplenciaPMQC=[],
    )
    posto = normalizar_posto(registro)

    assert posto["cnpj"] == registro["cnpj"]
    assert posto["razao_social"] == registro["razaoSocial"]
    assert posto["autorizacao"] == registro["autorizacao"]
    assert posto["data_autorizacao"] == registro["dataPublicacao"]
    assert posto["endereco"] == registro["endereco"]
    assert posto["municipio"] == registro["municipio"]
    assert posto["uf"] == registro["uf"]
    assert posto["combustiveis"] == ["Gasolina C"]
    assert posto["validacao_geografica"] == registro["validacao"]
    assert posto["situacao_regulatoria"] == 400
    assert posto["observacao_anp"] == "Posto desativado."
    assert posto["status_sigaf"] == ""
    assert posto["inadimplencia_pmqc"] == []
    assert posto["status_sigaf_presente"] is True
    assert posto["inadimplencia_pmqc_presente"] is True


def test_ordenacao_prioriza_classificacao_pontuacao_distancia_e_cnpj():
    geometria = [[0.0, 0.0], [1.0, 0.0]]
    postos = [
        {
            "cnpj": "A",
            "latitude": 0.001,
            "longitude": 0.1,
            "classificacao_operacional": "sem_alerta_identificado",
            "avaliacao": {"pontuacao": 90},
        },
        {
            "cnpj": "B",
            "latitude": 0.002,
            "longitude": 0.1,
            "classificacao_operacional": "sem_alerta_identificado",
            "avaliacao": {"pontuacao": 100},
        },
        {
            "cnpj": "C",
            "latitude": 0.001,
            "longitude": 0.1,
            "classificacao_operacional": "sem_alerta_identificado",
            "avaliacao": {"pontuacao": 100},
        },
        {
            "cnpj": "F",
            "latitude": 0.001,
            "longitude": 0.1,
            "classificacao_operacional": "sem_alerta_identificado",
            "avaliacao": {"pontuacao": 100},
        },
        {
            "cnpj": "D",
            "latitude": 0.0,
            "longitude": 0.1,
            "classificacao_operacional": "com_alerta",
            "avaliacao": {"pontuacao": 100},
        },
        {
            "cnpj": "E",
            "latitude": 0.0,
            "longitude": 0.1,
            "classificacao_operacional": "nao_recomendado",
            "avaliacao": {"pontuacao": 100},
        },
    ]

    ordenados = filtrar_postos_proximos(postos, geometria)

    assert [posto["cnpj"] for posto in ordenados] == [
        "C",
        "F",
        "B",
        "A",
        "D",
        "E",
    ]
    assert ordenados == sorted(ordenados, key=chave_ordenacao_posto)


def test_classificacao_ausente_ou_desconhecida_tem_prioridade_intermediaria():
    postos = [
        {"cnpj": "E", "classificacao_operacional": "nao_recomendado"},
        {"cnpj": "D"},
        {"cnpj": "C", "classificacao_operacional": "classificacao_nova"},
        {"cnpj": "B", "classificacao_operacional": "com_alerta"},
        {
            "cnpj": "A",
            "classificacao_operacional": "sem_alerta_identificado",
        },
    ]

    ordenados = sorted(postos, key=chave_ordenacao_posto)

    assert [posto["cnpj"] for posto in ordenados] == [
        "A",
        "B",
        "C",
        "D",
        "E",
    ]


def test_codigos_200_400_300_325_nao_sao_interpretados_sem_texto():
    for codigo in (200, 300, 325, 400):
        posto = normalizar_posto(
            registro_anp(situacaoConstatada=codigo, observacao="")
        )
        assert posto["classificacao_operacional"] == "sem_alerta_identificado"

