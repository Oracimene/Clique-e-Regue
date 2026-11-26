import pytest

from app.main import PROGRESSAO
from app.progressao import (
    niveis_alcancados,
    nivel_do_xp,
    novas_conquistas,
    resumo_nivel,
    somar,
    validar_config,
)

XP = {"cliques": 1, "colheitas": 5}
NIVEIS = [
    {"nivel": 1, "titulo": "A", "xp": 0, "recompensa_moedas": 0},
    {"nivel": 2, "titulo": "B", "xp": 10, "recompensa_moedas": 5},
    {"nivel": 3, "titulo": "C", "xp": 30, "recompensa_moedas": 8},
]
CONQUISTAS = [
    {"id": "c10", "nome": "Dez", "descricao": "d", "contador": "cliques", "meta": 10, "recompensa_moedas": 3},
    {"id": "h1", "nome": "Uma", "descricao": "d", "contador": "colheitas", "meta": 1, "recompensa_moedas": 4},
]


def test_somar_acumula_contadores_e_xp():
    contadores, xp = somar({"cliques": 4}, XP, {"cliques": 2, "colheitas": 1})
    assert contadores == {"cliques": 6, "colheitas": 1}
    assert xp == 2 + 5


def test_somar_ignora_zero_e_negativo_e_recusa_acao_desconhecida():
    assert somar({}, XP, {"cliques": 0, "colheitas": -3}) == ({}, 0)
    with pytest.raises(ValueError):
        somar({}, XP, {"voar": 1})


@pytest.mark.parametrize("xp,nivel", [(0, 1), (9, 1), (10, 2), (29, 2), (30, 3), (9999, 3)])
def test_nivel_do_xp(xp, nivel):
    assert nivel_do_xp(NIVEIS, xp) == nivel


def test_niveis_alcancados_lista_todos_os_que_passou_de_uma_vez():
    assert [n["nivel"] for n in niveis_alcancados(NIVEIS, 1, 35)] == [2, 3]
    assert niveis_alcancados(NIVEIS, 3, 35) == []  # já recompensado


def test_novas_conquistas_so_as_que_bateram_meta_e_nao_foram_ganhas():
    assert [c["id"] for c in novas_conquistas(CONQUISTAS, {"cliques": 10, "colheitas": 1}, set())] == ["c10", "h1"]
    assert [c["id"] for c in novas_conquistas(CONQUISTAS, {"cliques": 10, "colheitas": 1}, {"c10"})] == ["h1"]
    assert novas_conquistas(CONQUISTAS, {"cliques": 9}, set()) == []


def test_resumo_nivel_mostra_quanto_falta_e_o_maximo():
    assert resumo_nivel(NIVEIS, 15) == {
        "nivel": 2, "titulo": "B", "xp": 15, "xp_nivel": 10, "xp_proximo": 30, "proximo_titulo": "C",
    }
    maximo = resumo_nivel(NIVEIS, 100)
    assert maximo["xp_proximo"] is None and maximo["proximo_titulo"] is None


def test_config_do_jogo_e_valida():
    validar_config(PROGRESSAO)
    assert len(PROGRESSAO["niveis"]) >= 5
    assert len(PROGRESSAO["conquistas"]) >= 8
    assert all("—" not in n["titulo"] for n in PROGRESSAO["niveis"])


@pytest.mark.parametrize("config", [
    {"xp_por_acao": {}, "niveis": NIVEIS, "conquistas": []},
    {"xp_por_acao": XP, "niveis": [{**NIVEIS[0], "xp": 5}], "conquistas": []},
    {"xp_por_acao": XP, "niveis": [NIVEIS[0], {**NIVEIS[1], "xp": 0}], "conquistas": []},
    {"xp_por_acao": XP, "niveis": NIVEIS, "conquistas": [CONQUISTAS[0], CONQUISTAS[0]]},
    {"xp_por_acao": XP, "niveis": NIVEIS, "conquistas": [{**CONQUISTAS[0], "contador": "voar"}]},
    {"xp_por_acao": XP, "niveis": NIVEIS, "conquistas": [{**CONQUISTAS[0], "meta": 0}]},
    {"xp_por_acao": {"cliques": -1}, "niveis": NIVEIS, "conquistas": []},
])
def test_validar_config_rejeita_dados_ruins(config):
    with pytest.raises(ValueError):
        validar_config(config)
