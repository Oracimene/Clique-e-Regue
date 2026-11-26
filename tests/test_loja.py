import pytest

from app.loja import CompraInvalida, bonus, custo_da_compra, preco, validar_melhorias
from app.main import MELHORIAS_LISTA

MELHORIA = {"id": "m", "efeito": "moedas_por_fruto", "valor_por_nivel": 1, "precos": [10, 20]}


def test_preco_sobe_por_nivel_e_acaba_no_maximo():
    assert preco(MELHORIA, 0) == 10
    assert preco(MELHORIA, 1) == 20
    assert preco(MELHORIA, 2) is None


def test_custo_da_compra():
    assert custo_da_compra(MELHORIA, 0, 10) == 10
    with pytest.raises(CompraInvalida, match="faltam 5"):
        custo_da_compra(MELHORIA, 1, 15)
    with pytest.raises(CompraInvalida, match="máximo"):
        custo_da_compra(MELHORIA, 2, 999)


def test_bonus_soma_niveis_do_mesmo_efeito():
    outra = {**MELHORIA, "id": "n", "valor_por_nivel": 2}
    assert bonus([MELHORIA, outra], {"m": 2, "n": 1}, "moedas_por_fruto") == 4
    assert bonus([MELHORIA, outra], {}, "moedas_por_fruto") == 0
    assert bonus([MELHORIA], {"m": 2}, "frutos_maximos") == 0


def test_melhorias_do_jogo_sao_validas_e_educativas():
    validar_melhorias(MELHORIAS_LISTA)
    for m in MELHORIAS_LISTA:
        assert m["descricao"] and m["educativo"]


@pytest.mark.parametrize("melhorias", [
    [MELHORIA, MELHORIA],
    [{**MELHORIA, "efeito": "voar"}],
    [{**MELHORIA, "precos": []}],
    [{**MELHORIA, "precos": [20, 10]}],
    [{**MELHORIA, "precos": [0]}],
    [{**MELHORIA, "efeito": "economia_agua", "valor_por_nivel": 0.5, "precos": [1, 2]}],
])
def test_validar_melhorias_rejeita_dados_ruins(melhorias):
    with pytest.raises(ValueError):
        validar_melhorias(melhorias)


@pytest.mark.parametrize("melhoria", [
    {**MELHORIA, "efeito": "frutos_mais_rapidos", "valor_por_nivel": 0.5, "precos": [1, 2]},  # 100%
    {**MELHORIA, "efeito": "colher_tudo", "precos": [10, 20]},  # colher tudo com 2 níveis
])
def test_validar_melhorias_novas_rejeita_dados_ruins(melhoria):
    with pytest.raises(ValueError):
        validar_melhorias([melhoria])
