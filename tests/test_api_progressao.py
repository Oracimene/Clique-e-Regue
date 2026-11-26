import json
import re

import app.main as main
from app import db
from app.models import Plantio, Progresso


def clicar(cliente):
    return cliente.post("/api/plantio/acao", json={"acao": "clicar"})


def progresso(cliente):
    return cliente.get("/api/progresso").get_json()


def conquista(dados, conquista_id):
    return next(c for c in dados["conquistas"] if c["id"] == conquista_id)


def test_jogador_novo_comeca_no_nivel_1(cliente):
    dados = progresso(cliente)
    assert (dados["nivel"], dados["titulo"], dados["xp"]) == (1, "Semente curiosa", 0)
    assert dados["xp_proximo"] == 30
    assert not any(c["obtida"] for c in dados["conquistas"])
    assert dados["evento"] is None


def test_tela_do_jogo_mostra_nivel_e_aba_de_conquistas(cliente):
    html = cliente.get("/jogo").get_data(as_text=True)
    for trecho in ['id="selo-nivel"', "Semente curiosa", 'data-aba="conquistas"', 'id="modal-evento"']:
        assert trecho in html


def test_clicar_da_xp_e_conta_para_conquista(cliente):
    dados = clicar(cliente).get_json()["progresso"]
    assert dados["xp"] == 1
    assert conquista(dados, "maos_a_terra")["atual"] == 1


def test_conquista_paga_moedas_uma_vez_so(cliente):
    novidades = []
    for _ in range(12):
        novidades += clicar(cliente).get_json()["novidades"]
    ganhas = [n for n in novidades if n["tipo"] == "conquista"]
    assert [n["titulo"] for n in ganhas] == ["Conquista: Mãos à terra"]
    dados = progresso(cliente)
    assert conquista(dados, "maos_a_terra")["obtida"] is True
    # 5 da conquista; ainda sem nível novo (12 cliques + 1 estágio = 22 XP < 30).
    assert dados["moedas"] == 5


def test_subir_de_nivel_paga_recompensa_e_avisa(app, cliente):
    with app.app_context():
        db.session.add(Progresso(user_id=1, xp=29, nivel_recompensado=1, contadores={},
                                 eventos_vistos=0, cliques_desde_evento=0))
        db.session.commit()
    resp = clicar(cliente).get_json()
    assert resp["progresso"]["nivel"] == 2
    assert resp["progresso"]["titulo"] == "Broto da várzea"
    nivel = [n for n in resp["novidades"] if n["tipo"] == "nivel"]
    assert nivel == [{"tipo": "nivel", "icone": "⭐", "titulo": "Nível 2: Broto da várzea", "recompensa_moedas": 10}]
    assert resp["progresso"]["moedas"] == 10
    # Clicar de novo no mesmo nível não paga de novo.
    assert not [n for n in clicar(cliente).get_json()["novidades"] if n["tipo"] == "nivel"]
    assert progresso(cliente)["moedas"] == 10


def test_pular_varios_niveis_de_uma_vez_paga_todos(app, cliente):
    with app.app_context():
        db.session.add(Progresso(user_id=1, xp=399, nivel_recompensado=1, contadores={},
                                 eventos_vistos=0, cliques_desde_evento=0))
        db.session.commit()
    resp = clicar(cliente).get_json()
    assert resp["progresso"]["nivel"] == 5
    assert [n["titulo"][:8] for n in resp["novidades"] if n["tipo"] == "nivel"] == [
        "Nível 2:", "Nível 3:", "Nível 4:", "Nível 5:",
    ]
    assert resp["progresso"]["moedas"] == 10 + 15 + 20 + 30


def test_cuidado_colheita_e_compra_contam_xp(app, cliente, relogio, dar_moedas):
    cliente.get("/api/plantio")
    with app.app_context():
        from app.models import Necessidades
        registro = db.session.get(Necessidades, Plantio.query.first().id)
        registro.valores = {**registro.valores, "agua": 10}
        db.session.commit()
    assert cliente.post("/api/plantio/cuidado", json={"cuidado": "regar"}).get_json()["progresso"]["xp"] == 2

    dar_moedas(100)
    resp = cliente.post("/api/loja/terra_preta/comprar").get_json()
    assert resp["progresso"]["xp"] == 12
    assert any(n["titulo"] == "Conquista: Primeira melhoria" for n in resp["novidades"])


def test_acao_recusada_nao_da_xp(cliente):
    cliente.post("/api/plantio/acao", json={"acao": "voar"})
    cliente.post("/api/plantio/cuidado", json={"cuidado": "regar"})  # água cheia: recusado
    cliente.post("/api/loja/terra_preta/comprar")  # sem moedas
    assert progresso(cliente)["xp"] == 0


def test_progresso_e_de_cada_jogador(app, cliente):
    for _ in range(3):
        clicar(cliente)
    outro = app.test_client()
    outro.post("/cadastro", data={"username": "outro", "password": "123456", "confirm": "123456"})
    assert outro.get("/api/progresso").get_json()["xp"] == 0


def test_progresso_exige_login(app):
    assert app.test_client().get("/api/progresso").status_code == 302


# ---------- Contas de antes da progressão ----------

def conta_antiga(app, com_progresso_zerado=False):
    """Simula uma conta que jogou antes da progressão existir: comprou todas as
    melhorias, tem 3 árvores, colheu 5 vezes e o vaso está no 3º estágio."""
    from app.models import Arvore, Jogador, Melhoria
    cliente_antigo = app.test_client()
    cliente_antigo.post("/cadastro", data={"username": "antigo", "password": "123456", "confirm": "123456"})
    with app.app_context():
        from app.models import User
        uid = User.query.filter_by(username="antigo").first().id
        agora = main._agora()
        for _ in range(3):
            db.session.add(Arvore(user_id=uid, planta_id="acai", frutos=0, atualizado_em=agora, colheitas=1))
        db.session.add(Jogador(user_id=uid, moedas=7, colheitas=5))
        for m in main.MELHORIAS_LISTA:
            db.session.add(Melhoria(user_id=uid, melhoria_id=m["id"], nivel=len(m["precos"])))
        db.session.add(Plantio(user_id=uid, planta_id="acai", estagio=2, progresso=3))
        if com_progresso_zerado:  # abriu o jogo hoje, antes desta correção
            db.session.add(Progresso(user_id=uid, xp=0, nivel_recompensado=1, contadores={},
                                     eventos_vistos=0, cliques_desde_evento=0))
        db.session.commit()
    return cliente_antigo


def test_conta_antiga_recebe_conquistas_do_que_ja_fez(app, cliente):
    antigo = conta_antiga(app)
    dados = antigo.get("/api/progresso").get_json()
    obtidas = {c["id"] for c in dados["conquistas"] if c["obtida"]}
    assert {"primeira_melhoria", "primeiro_acaizeiro", "acaizal", "primeira_colheita", "maos_a_terra"} <= obtidas
    assert "carinho" not in obtidas  # cuidados não ficam salvos: começam a contar agora
    assert dados["xp"] > 0 and dados["nivel"] > 1
    # Recebeu as moedas das conquistas e dos níveis.
    premios = sum(n["recompensa_moedas"] for n in dados["novidades"])
    assert premios > 0
    assert dados["moedas"] == 7 + premios
    assert dados["novidades"][0]["tipo"] == "aviso"  # avisa que contou o progresso anterior


def test_recalculo_nao_paga_duas_vezes(app, cliente):
    antigo = conta_antiga(app)
    primeira = antigo.get("/api/progresso").get_json()
    segunda = antigo.get("/api/progresso").get_json()
    assert segunda["novidades"] == []
    assert segunda["moedas"] == primeira["moedas"]
    assert segunda["xp"] == primeira["xp"]
    # Abrir o jogo também não paga de novo.
    antigo.get("/jogo")
    assert antigo.get("/api/progresso").get_json()["moedas"] == primeira["moedas"]


def test_conta_que_ja_tinha_progresso_zerado_tambem_e_corrigida(app, cliente):
    antigo = conta_antiga(app, com_progresso_zerado=True)
    dados = antigo.get("/api/progresso").get_json()
    assert next(c for c in dados["conquistas"] if c["id"] == "primeira_melhoria")["obtida"] is True


def test_tela_do_jogo_avisa_o_recalculo(app, cliente):
    antigo = conta_antiga(app)
    html = antigo.get("/jogo").get_data(as_text=True)
    bloco = re.search(r'<script id="novidades-iniciais" type="application/json">(.*?)</script>', html, re.S)
    titulos = [n["titulo"] for n in json.loads(bloco[1])]
    assert "Conquista: Primeira melhoria" in titulos


def test_jogador_novo_nao_ganha_nada_de_graca(cliente):
    dados = cliente.get("/api/progresso").get_json()
    assert dados["xp"] == 0 and dados["novidades"] == [] and dados["moedas"] == 0


def test_quem_joga_normalmente_nunca_ganha_xp_duplicado(app, cliente, relogio, dar_moedas):
    """Ciclo completo jogando de verdade: o recálculo nunca acha diferença."""
    avisos, xp_esperado = [], 0
    for _ in range(400):
        resp = clicar(cliente)
        if resp.status_code == 400:
            relogio(15)
            for cuidado in ("regar", "luz", "adubar"):
                r = cliente.post("/api/plantio/cuidado", json={"cuidado": cuidado})
                if r.status_code == 200:
                    avisos += [n for n in r.get_json()["novidades"] if n["tipo"] == "aviso"]
            continue
        dados = resp.get_json()
        avisos += [n for n in dados["novidades"] if n["tipo"] == "aviso"]
        if dados["nova_arvore"]:
            break
    arvore = cliente.get("/api/colecao").get_json()["arvores"][0]
    r = cliente.post(f"/api/colecao/{arvore['id']}/colher").get_json()
    avisos += [n for n in r["novidades"] if n["tipo"] == "aviso"]
    dar_moedas(500)
    r = cliente.post("/api/loja/terra_preta/comprar").get_json()
    avisos += [n for n in r["novidades"] if n["tipo"] == "aviso"]
    avisos += [n for n in progresso(cliente)["novidades"] if n["tipo"] == "aviso"]
    assert avisos == []
