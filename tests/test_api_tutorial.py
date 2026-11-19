import json
import re


def finalizar(cliente, acao, passo):
    return cliente.post("/api/tutorial", json={"acao": acao, "passo": passo})


def total(cliente):
    return len(cliente.get("/api/tutorial").get_json()["passos"])


def dados_da_pagina(cliente):
    html = cliente.get("/jogo").get_data(as_text=True)
    bloco = re.search(r'<script id="tutorial-dados" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(bloco[1])


def test_jogador_novo_ve_o_tutorial(cliente):
    dados = dados_da_pagina(cliente)
    assert dados["pendente"] is True
    assert dados["passos"][0]["id"] == "boas_vindas"


def test_tela_tem_botao_para_rever_e_carrega_o_script(cliente):
    html = cliente.get("/jogo").get_data(as_text=True)
    assert 'id="abrir-tutorial"' in html
    assert 'id="tutorial"' in html
    assert "js/tutorial.js" in html


def test_concluir_no_ultimo_passo_nao_mostra_mais(cliente):
    resp = finalizar(cliente, "concluir", total(cliente) - 1)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "concluido"
    assert dados_da_pagina(cliente)["pendente"] is False


def test_pular_nao_mostra_mais(cliente):
    resp = finalizar(cliente, "pular", 2)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "pulado"
    assert cliente.get("/api/tutorial").get_json()["pendente"] is False


def test_rever_e_terminar_de_novo_atualiza_sem_erro(cliente):
    assert finalizar(cliente, "pular", 0).status_code == 200
    resp = finalizar(cliente, "concluir", total(cliente) - 1)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "concluido"


def test_tutorial_e_de_cada_jogador(app, cliente):
    finalizar(cliente, "pular", 0)
    outro = app.test_client()
    outro.post("/cadastro", data={"username": "outro", "password": "123456", "confirm": "123456"})
    assert outro.get("/api/tutorial").get_json()["pendente"] is True


def test_pedidos_invalidos_retornam_400_e_nao_gravam(cliente):
    n = total(cliente)
    corpos = [
        {"acao": "fechar", "passo": 0},
        {"acao": "concluir", "passo": 0},  # concluir sem chegar ao fim
        {"acao": "pular", "passo": n},  # passo que não existe
        {"acao": "pular", "passo": -1},
        {"acao": "pular", "passo": "2"},
        {"acao": "pular"},
        {},
        ["pular", 0],
    ]
    for corpo in corpos:
        resp = cliente.post("/api/tutorial", json=corpo)
        assert resp.status_code == 400, corpo
        assert resp.get_json()["erro"]
    assert cliente.post("/api/tutorial", data="pular").status_code == 400  # sem JSON
    assert cliente.get("/api/tutorial").get_json()["pendente"] is True


def test_tutorial_exige_login(app):
    anonimo = app.test_client()
    assert anonimo.get("/api/tutorial").status_code == 302
    assert anonimo.post("/api/tutorial", json={"acao": "pular", "passo": 0}).status_code == 302
