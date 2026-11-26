import re

import pytest

from app.main import TUTORIAL
from app.tutorial import TutorialInvalido, validar_finalizacao, validar_passos

PASSOS = [
    {"id": "a", "titulo": "A", "texto": "Texto A", "alvo": None, "aba": None, "espera": None},
    {"id": "b", "titulo": "B", "texto": "Texto B", "alvo": "#planta", "aba": "vaso", "espera": "clique_planta"},
    {"id": "c", "titulo": "C", "texto": "Texto C", "alvo": None, "aba": None, "espera": None},
]


def test_concluir_so_no_ultimo_passo():
    assert validar_finalizacao("concluir", 2, 3) == "concluido"
    with pytest.raises(TutorialInvalido, match="último passo"):
        validar_finalizacao("concluir", 1, 3)


def test_pular_vale_em_qualquer_passo():
    assert [validar_finalizacao("pular", i, 3) for i in range(3)] == ["pulado"] * 3


@pytest.mark.parametrize("acao", [None, "", "fechar", "CONCLUIR", 1, ["pular"]])
def test_acao_invalida(acao):
    with pytest.raises(TutorialInvalido, match="Ação inválida"):
        validar_finalizacao(acao, 0, 3)


@pytest.mark.parametrize("passo", [None, -1, 3, 99, "0", 1.0, True])
def test_passo_invalido(passo):
    with pytest.raises(TutorialInvalido, match="Passo inválido"):
        validar_finalizacao("pular", passo, 3)


def test_validar_passos_aceita_passos_bons():
    validar_passos(PASSOS)


@pytest.mark.parametrize("passos", [
    PASSOS[:1],  # um passo só
    [PASSOS[0], PASSOS[0], PASSOS[2]],  # id repetido
    [{**PASSOS[0], "texto": ""}, PASSOS[2]],  # sem texto
    [{**PASSOS[0], "aba": "jardim"}, PASSOS[2]],  # aba desconhecida
    [{**PASSOS[0], "espera": "clique_planta"}, PASSOS[2]],  # espera sem alvo
    [PASSOS[0], PASSOS[1]],  # último passo esperando ação
    [{**PASSOS[0], "alvo": 5}, PASSOS[2]],
])
def test_validar_passos_rejeita_dados_ruins(passos):
    with pytest.raises(ValueError):
        validar_passos(passos)


# ---------- Conteúdo do tutorial do jogo ----------

def test_tutorial_do_jogo_e_valido_e_cobre_as_mecanicas():
    validar_passos(TUTORIAL)
    ids = [p["id"] for p in TUTORIAL]
    assert ids[0] == "boas_vindas" and ids[-1] == "fim"
    for mecanica in ["planta", "progresso", "necessidades", "cuidados", "colecao", "loja", "progressao", "enciclopedia"]:
        assert mecanica in ids
    # O passo da planta é interativo: o jogador aprende clicando.
    assert next(p for p in TUTORIAL if p["id"] == "planta")["espera"] == "clique_planta"


def test_textos_curtos_e_sem_travessao():
    for passo in TUTORIAL:
        assert len(passo["texto"]) <= 260, passo["id"]  # cabe no balão sem rolar
        assert "—" not in passo["texto"] + passo["titulo"]


def _existe_na_pagina(seletor, html):
    if seletor.startswith("#"):
        return f'id="{seletor[1:]}"' in html
    if seletor.startswith("."):
        return re.search(rf'class="([^"]* )?{re.escape(seletor[1:])}( [^"]*)?"', html) is not None
    atributo = re.fullmatch(r'\[([\w-]+)="([^"]+)"\]', seletor)
    return atributo is not None and f'{atributo[1]}="{atributo[2]}"' in html


def test_todo_alvo_do_tutorial_existe_na_tela_do_jogo(cliente):
    html = cliente.get("/jogo").get_data(as_text=True)
    for passo in TUTORIAL:
        if passo["alvo"]:
            assert _existe_na_pagina(passo["alvo"], html), passo["alvo"]
