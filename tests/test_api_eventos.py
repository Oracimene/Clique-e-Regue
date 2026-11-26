import json
import re

import app.main as main
from app import db
from app.models import Necessidades, Plantio, Progresso

PRIMEIRO = main.EVENTOS[0]


def clicar(cliente):
    return cliente.post("/api/plantio/acao", json={"acao": "clicar"})


def responder(cliente, evento_id, resposta):
    return cliente.post("/api/eventos/responder", json={"evento": evento_id, "resposta": resposta})


def disparar_evento(cliente, relogio=None):
    """Clica até aparecer um evento (cuidando da planta se precisar)."""
    for _ in range(200):
        resp = clicar(cliente)
        if resp.status_code == 400:
            for cuidado in ("regar", "luz", "adubar"):
                cliente.post("/api/plantio/cuidado", json={"cuidado": cuidado})
            continue
        if resp.get_json()["evento"]:
            return resp.get_json()
    raise AssertionError("Nenhum evento apareceu")


def definir_agua(app, valor):
    with app.app_context():
        registro = db.session.get(Necessidades, Plantio.query.first().id)
        registro.valores = {**registro.valores, "agua": valor}
        db.session.commit()


def test_evento_aparece_depois_de_n_cliques(cliente):
    n = main.EVENTOS_CONFIG["cliques_entre_eventos"]
    for _ in range(n - 1):
        assert clicar(cliente).get_json()["evento"] is None
    resp = clicar(cliente).get_json()
    assert resp["evento"]["id"] == PRIMEIRO["id"]
    assert resp["progresso"]["evento"]["id"] == PRIMEIRO["id"]


def test_evento_nao_entrega_a_resposta_antes_de_responder(cliente):
    resp = disparar_evento(cliente)
    for dados in (resp["evento"], cliente.get("/api/progresso").get_json()["evento"]):
        assert "correta" not in dados and "explicacao" not in dados


def test_evento_aparece_na_tela_ao_recarregar(cliente):
    disparar_evento(cliente)
    html = cliente.get("/jogo").get_data(as_text=True)
    bloco = re.search(r'<script id="progresso-inicial" type="application/json">(.*?)</script>', html, re.S)
    assert json.loads(bloco[1])["evento"]["titulo"] == PRIMEIRO["titulo"]


def test_acertar_da_moedas_efeito_e_explicacao(app, cliente):
    evento = disparar_evento(cliente)["evento"]
    definir_agua(app, 40)
    antes = cliente.get("/api/progresso").get_json()["moedas"]
    resp = responder(cliente, evento["id"], PRIMEIRO["correta"])
    assert resp.status_code == 200
    dados = resp.get_json()
    assert dados["acertou"] is True
    assert dados["correta"] == PRIMEIRO["correta"]
    assert dados["explicacao"] == PRIMEIRO["explicacao"]
    assert dados["recompensa_moedas"] == PRIMEIRO["recompensa_moedas"]
    bonus = sum(n["recompensa_moedas"] for n in dados["novidades"])
    assert dados["progresso"]["moedas"] == antes + PRIMEIRO["recompensa_moedas"] + bonus
    agua = next(n for n in dados["estado"]["necessidades"] if n["id"] == "agua")
    assert agua["valor"] == 70  # 40 + 30 da chuva
    assert dados["progresso"]["evento"] is None


def test_errar_nao_da_moedas_mas_mostra_explicacao(app, cliente):
    evento = disparar_evento(cliente)["evento"]
    definir_agua(app, 40)
    antes = cliente.get("/api/progresso").get_json()
    errada = (PRIMEIRO["correta"] + 1) % len(PRIMEIRO["opcoes"])
    dados = responder(cliente, evento["id"], errada).get_json()
    assert dados["acertou"] is False
    assert dados["recompensa_moedas"] == 0 and dados["efeito"] == {}
    assert dados["explicacao"] == PRIMEIRO["explicacao"]
    agua = next(n for n in dados["estado"]["necessidades"] if n["id"] == "agua")
    assert agua["valor"] == 40
    # Participar ainda dá um pouco de XP.
    assert dados["progresso"]["xp"] == antes["xp"] + main.XP_POR_ACAO["eventos_respondidos"]


def test_nao_responde_o_mesmo_evento_duas_vezes(cliente):
    evento = disparar_evento(cliente)["evento"]
    assert responder(cliente, evento["id"], PRIMEIRO["correta"]).status_code == 200
    resp = responder(cliente, evento["id"], PRIMEIRO["correta"])
    assert resp.status_code == 400
    assert "Não há nenhum evento" in resp.get_json()["erro"]


def test_proximo_evento_e_outro(cliente):
    evento = disparar_evento(cliente)["evento"]
    responder(cliente, evento["id"], 0)
    assert disparar_evento(cliente)["evento"]["id"] == main.EVENTOS[1]["id"]


def test_evento_pendente_nao_bloqueia_o_jogo_nem_empilha(cliente):
    disparar_evento(cliente)
    n = main.EVENTOS_CONFIG["cliques_entre_eventos"]
    for _ in range(n + 5):
        resp = clicar(cliente)
        if resp.status_code == 200:
            assert resp.get_json()["evento"] is None  # não aparece outro por cima
    assert cliente.get("/api/progresso").get_json()["evento"]["id"] == PRIMEIRO["id"]


def test_respostas_invalidas(cliente):
    assert responder(cliente, "chuva", 0).status_code == 400  # nenhum evento aberto
    evento = disparar_evento(cliente)["evento"]
    assert responder(cliente, "outro_evento", 0).status_code == 409
    for resposta in [None, -1, 99, "1", True]:
        resp = responder(cliente, evento["id"], resposta)
        assert resp.status_code == 400, resposta
    for corpo in [{}, {"evento": evento["id"]}, ["x"]]:
        assert cliente.post("/api/eventos/responder", json=corpo).status_code in (400, 409)
    assert cliente.post("/api/eventos/responder", data="x").status_code == 409
    # Nada disso fechou o evento.
    assert cliente.get("/api/progresso").get_json()["evento"]["id"] == evento["id"]


def test_resposta_concorrente_nao_paga_duas_vezes(app, cliente, monkeypatch):
    evento = disparar_evento(cliente)["evento"]
    original = main.corrigir

    def responder_no_meio(ev, resposta):
        with app.app_context():
            Progresso.query.first().evento_atual = None
            db.session.commit()
        return original(ev, resposta)

    monkeypatch.setattr(main, "corrigir", responder_no_meio)
    antes = cliente.get("/api/progresso").get_json()["moedas"]
    resp = responder(cliente, evento["id"], PRIMEIRO["correta"])
    assert resp.status_code == 409
    assert resp.get_json()["progresso"]["moedas"] == antes


def test_eventos_contam_para_conquistas(cliente):
    for _ in range(3):
        evento = disparar_evento(cliente)["evento"]
        certo = main.EVENTOS_POR_ID[evento["id"]]["correta"]
        dados = responder(cliente, evento["id"], certo).get_json()
    curioso = next(c for c in dados["progresso"]["conquistas"] if c["id"] == "curioso")
    assert curioso["obtida"] is True


def test_eventos_exigem_login(app):
    assert app.test_client().post("/api/eventos/responder", json={"evento": "chuva", "resposta": 0}).status_code == 302
