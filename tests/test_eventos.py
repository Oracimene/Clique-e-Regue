import pytest

from app.eventos import RespostaInvalida, corrigir, deve_disparar, proximo_evento, publico, validar_config
from app.main import EVENTOS_CONFIG

EVENTO = {
    "id": "chuva", "titulo": "Chuva", "icone": "🌧️", "texto": "Choveu.", "pergunta": "Qual?",
    "opcoes": ["A", "B", "C"], "correta": 1, "explicacao": "Porque sim.", "recompensa_moedas": 5,
    "efeito": {"agua": 30},
}
NECESSIDADES = {"agua", "luz", "nutrientes"}


def test_dispara_a_cada_n_cliques_e_so_sem_evento_pendente():
    assert not deve_disparar(24, 25, None)
    assert deve_disparar(25, 25, None)
    assert not deve_disparar(99, 25, "chuva")


def test_eventos_seguem_em_ordem_e_recomecam():
    eventos = [{"id": "a"}, {"id": "b"}]
    assert [proximo_evento(eventos, i)["id"] for i in range(5)] == ["a", "b", "a", "b", "a"]


def test_versao_publica_nao_entrega_a_resposta():
    dados = publico(EVENTO)
    assert "correta" not in dados and "explicacao" not in dados
    assert dados["opcoes"] == ["A", "B", "C"]


def test_corrigir():
    assert corrigir(EVENTO, 1) is True
    assert corrigir(EVENTO, 0) is False


@pytest.mark.parametrize("resposta", [None, -1, 3, "1", 1.0, True, [1]])
def test_resposta_invalida(resposta):
    with pytest.raises(RespostaInvalida):
        corrigir(EVENTO, resposta)


def test_eventos_do_jogo_sao_validos_e_variados():
    validar_config(EVENTOS_CONFIG, NECESSIDADES)
    eventos = EVENTOS_CONFIG["eventos"]
    assert len(eventos) >= 6
    # A alternativa certa não fica sempre na mesma posição.
    assert len({e["correta"] for e in eventos}) >= 3
    for e in eventos:
        assert "—" not in e["texto"] + e["pergunta"] + e["explicacao"]


@pytest.mark.parametrize("mudanca", [
    {"opcoes": ["A"]},
    {"opcoes": ["A", "A"]},
    {"correta": 3},
    {"pergunta": ""},
    {"explicacao": ""},
    {"efeito": {"fogo": 10}},
    {"efeito": {"agua": -5}},
    {"recompensa_moedas": -1},
])
def test_validar_config_rejeita_eventos_ruins(mudanca):
    with pytest.raises(ValueError):
        validar_config({"cliques_entre_eventos": 5, "eventos": [{**EVENTO, **mudanca}]}, NECESSIDADES)


def test_validar_config_rejeita_intervalo_ruim():
    for valor in [0, -1, "5", None]:
        with pytest.raises(ValueError):
            validar_config({"cliques_entre_eventos": valor, "eventos": [EVENTO]}, NECESSIDADES)
