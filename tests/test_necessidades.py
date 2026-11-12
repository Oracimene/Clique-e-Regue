from datetime import datetime, timedelta

import pytest

from app.main import PLANTAS
from app.necessidades import (
    CuidadoInvalido,
    PlantaPrecisaDeCuidado,
    crescer,
    cuidar,
    decair,
    normalizar,
    recarga_restante,
    validar_config,
)

NECESSIDADES = [
    {"id": "agua", "perda_por_minuto": 10, "consumo_por_clique": 2, "alerta": "Com sede!"},
    {"id": "luz", "perda_por_minuto": 5, "consumo_por_clique": 1, "alerta": "Sem luz!"},
]
CUIDADOS = [
    {"id": "regar", "nome": "Regar", "necessidade": "agua", "recupera": 40, "recarga_segundos": 5,
     "excesso": "Água demais!"},
    {"id": "luz", "nome": "Luz", "necessidade": "luz", "recupera": 40, "recarga_segundos": 5,
     "excesso": "Luz demais!"},
]
T0 = datetime(2026, 11, 12, 12, 0, 0)


def test_necessidades_caem_com_o_tempo_sem_ficar_negativas():
    valores = {"agua": 100, "luz": 100}
    assert decair(valores, T0, T0 + timedelta(minutes=3), NECESSIDADES) == {"agua": 70, "luz": 85}
    assert decair(valores, T0, T0 + timedelta(hours=5), NECESSIDADES) == {"agua": 0, "luz": 0}


def test_relogio_voltando_nao_aumenta_necessidades():
    assert decair({"agua": 50, "luz": 50}, T0, T0 - timedelta(minutes=10), NECESSIDADES) == {"agua": 50, "luz": 50}


def test_economia_reduz_a_perda():
    resultado = decair({"agua": 100, "luz": 100}, T0, T0 + timedelta(minutes=2), NECESSIDADES, {"agua": 0.5})
    assert resultado == {"agua": 90, "luz": 90}


def test_clique_consome_e_da_bonus_quando_bem_cuidada():
    assert crescer({"agua": 100, "luz": 100}, NECESSIDADES) == ({"agua": 98, "luz": 99}, 1)
    assert crescer({"agua": 50, "luz": 100}, NECESSIDADES) == ({"agua": 48, "luz": 99}, 0)


def test_necessidade_zerada_impede_crescimento():
    with pytest.raises(PlantaPrecisaDeCuidado, match="Com sede!"):
        crescer({"agua": 0, "luz": 100}, NECESSIDADES)


def test_consumo_nao_deixa_necessidade_negativa():
    novos, _ = crescer({"agua": 1, "luz": 0.5}, NECESSIDADES)
    assert novos == {"agua": 0, "luz": 0}


@pytest.mark.parametrize("valores", [None, [], {"agua": "muito", "luz": -20}, {"agua": 500}])
def test_dados_corrompidos_sao_normalizados(valores):
    resultado = normalizar(valores, NECESSIDADES)
    assert set(resultado) == {"agua", "luz"}
    assert all(0 <= v <= 100 for v in resultado.values())


def test_cuidado_repoe_a_necessidade_sem_passar_de_100():
    assert cuidar({"agua": 20, "luz": 50}, "regar", CUIDADOS, NECESSIDADES, None, T0) == {"agua": 60, "luz": 50}
    assert cuidar({"agua": 80, "luz": 50}, "regar", CUIDADOS, NECESSIDADES, None, T0)["agua"] == 100


@pytest.mark.parametrize("cuidado", [None, "", "pular", "REGAR", 5, ["regar"]])
def test_cuidado_invalido(cuidado):
    with pytest.raises(CuidadoInvalido):
        cuidar({"agua": 20, "luz": 20}, cuidado, CUIDADOS, NECESSIDADES, None, T0)


def test_cuidado_em_recarga_e_recusado():
    with pytest.raises(CuidadoInvalido, match="Espere 2s"):
        cuidar({"agua": 20, "luz": 20}, "regar", CUIDADOS, NECESSIDADES, T0, T0 + timedelta(seconds=3))
    assert cuidar({"agua": 20, "luz": 20}, "regar", CUIDADOS, NECESSIDADES, T0, T0 + timedelta(seconds=5))


def test_excesso_e_recusado():
    with pytest.raises(CuidadoInvalido, match="Água demais!"):
        cuidar({"agua": 96, "luz": 20}, "regar", CUIDADOS, NECESSIDADES, None, T0)


def test_recarga_restante():
    assert recarga_restante(None, T0, 5) == 0
    assert recarga_restante(T0, T0 + timedelta(seconds=1.2), 5) == 4
    assert recarga_restante(T0, T0 + timedelta(seconds=9), 5) == 0


def test_config_do_acai_e_valida_e_educativa():
    planta = PLANTAS["acai"]
    validar_config(planta["necessidades"], planta["cuidados"])
    assert [n["id"] for n in planta["necessidades"]] == ["agua", "luz", "nutrientes"]
    for item in planta["necessidades"]:
        assert item["descricao"] and item["alerta"]
    for item in planta["cuidados"]:
        assert item["excesso"]


@pytest.mark.parametrize("necessidades,cuidados", [
    ([], []),
    (NECESSIDADES, CUIDADOS[:1]),  # luz sem cuidado que reponha
    (NECESSIDADES, CUIDADOS + [{"id": "x", "necessidade": "fogo", "recupera": 1, "recarga_segundos": 1}]),
    ([{**NECESSIDADES[0], "perda_por_minuto": -1}], CUIDADOS[:1]),
])
def test_validar_config_rejeita_dados_ruins(necessidades, cuidados):
    with pytest.raises(ValueError):
        validar_config(necessidades, cuidados)
