import app.main as main
from app import db
from app.models import Jogador, Plantio


def levar_ate_a_colecao(app, cliente):
    cliente.get("/api/plantio")
    with app.app_context():
        plantio = Plantio.query.first()
        plantio.estagio, plantio.progresso = 4, 59
        db.session.commit()
    assert cliente.post("/api/plantio/acao", json={"acao": "clicar"}).get_json()["nova_arvore"]
    return cliente.get("/api/colecao").get_json()["arvores"][0]


def colher(cliente, arvore_id):
    return cliente.post(f"/api/colecao/{arvore_id}/colher")


def comprar(cliente, melhoria_id):
    return cliente.post(f"/api/loja/{melhoria_id}/comprar")


def item(loja, melhoria_id):
    return next(m for m in loja["melhorias"] if m["id"] == melhoria_id)


def test_loja_lista_melhorias_com_preco_e_nivel(cliente):
    loja = cliente.get("/api/loja").get_json()
    assert loja["moedas"] == 0
    assert [m["id"] for m in loja["melhorias"]] == ["terra_preta", "irrigacao", "peconha", "manejo", "abelhas", "mutirao"]
    terra = item(loja, "terra_preta")
    assert (terra["nivel"], terra["nivel_maximo"], terra["preco"]) == (0, 3, 20)
    assert terra["educativo"]


def test_tela_do_jogo_tem_aba_da_loja(cliente):
    html = cliente.get("/jogo").get_data(as_text=True)
    assert "Loja" in html and "Terra preta" in html


def test_comprar_desconta_moedas_e_sobe_nivel(cliente, dar_moedas):
    dar_moedas(100)
    resp = comprar(cliente, "terra_preta")
    assert resp.status_code == 200
    loja = resp.get_json()["loja"]
    assert loja["moedas"] == 80 + 10  # +10 da conquista "Primeira melhoria"
    assert item(loja, "terra_preta")["nivel"] == 1
    assert item(loja, "terra_preta")["preco"] == 50
    assert cliente.get("/api/loja").get_json()["moedas"] == 90  # persistiu


def test_sem_moedas_suficientes_e_recusado(cliente, dar_moedas):
    dar_moedas(19)
    resp = comprar(cliente, "terra_preta")
    assert resp.status_code == 400
    assert "faltam 1" in resp.get_json()["erro"]
    assert resp.get_json()["loja"]["moedas"] == 19
    assert item(resp.get_json()["loja"], "terra_preta")["nivel"] == 0


def test_nivel_maximo_e_recusado(cliente, dar_moedas):
    dar_moedas(1000)
    for _ in range(3):
        assert comprar(cliente, "irrigacao").status_code == 200
    resp = comprar(cliente, "irrigacao")
    assert resp.status_code == 400
    assert "máximo" in resp.get_json()["erro"]
    loja = resp.get_json()["loja"]
    # 3 compras, +10 da conquista "Primeira melhoria" e +10 do nível 2 (30 de XP).
    assert loja["moedas"] == 1000 - 15 - 40 - 90 + 10 + 10
    assert item(loja, "irrigacao")["preco"] is None


def test_melhoria_inexistente_e_404(cliente, dar_moedas):
    dar_moedas(100)
    assert comprar(cliente, "foguete").status_code == 404
    assert cliente.get("/api/loja").get_json()["moedas"] == 100


def test_loja_exige_login(app):
    anonimo = app.test_client()
    assert anonimo.get("/api/loja").status_code == 302
    assert anonimo.post("/api/loja/terra_preta/comprar").status_code == 302


def test_compras_sao_de_cada_jogador(app, cliente, dar_moedas):
    dar_moedas(100)
    comprar(cliente, "peconha")
    outro = app.test_client()
    outro.post("/cadastro", data={"username": "outro", "password": "123456", "confirm": "123456"})
    assert item(outro.get("/api/loja").get_json(), "peconha")["nivel"] == 0


def test_compra_concorrente_nao_gasta_moedas_que_nao_existem(app, cliente, dar_moedas, monkeypatch):
    """Se outra compra gastar o saldo entre a leitura e a gravação, nada muda."""
    dar_moedas(20)
    original = main.custo_da_compra

    def gastar_no_meio(melhoria, nivel, moedas):
        with app.app_context():
            Jogador.query.first().moedas = 0
            db.session.commit()
        return original(melhoria, nivel, moedas)

    monkeypatch.setattr(main, "custo_da_compra", gastar_no_meio)
    resp = comprar(cliente, "terra_preta")
    assert resp.status_code == 409
    assert item(resp.get_json()["loja"], "terra_preta")["nivel"] == 0


# ---------- Efeitos das melhorias ----------

def test_terra_preta_aumenta_crescimento_por_clique(cliente, dar_moedas):
    dar_moedas(20)
    estado = comprar(cliente, "terra_preta").get_json()["estado"]
    assert estado["ganho_por_clique"] == 3  # 1 base + 1 terra preta + 1 bem cuidada
    resp = cliente.post("/api/plantio/acao", json={"acao": "clicar"}).get_json()
    assert resp["ganho"] == 3
    assert resp["estado"]["progresso"] == 3


def test_irrigacao_reduz_gasto_de_agua(cliente, dar_moedas):
    dar_moedas(15)
    comprar(cliente, "irrigacao")
    estado = cliente.post("/api/plantio/acao", json={"acao": "clicar"}).get_json()["estado"]
    agua = next(n for n in estado["necessidades"] if n["id"] == "agua")
    assert agua["valor"] == 98.9  # 1.5 * 0.75 = 1.125 em vez de 1.5
    assert agua["perda_por_minuto"] == 3


def test_peconha_e_manejo_melhoram_a_colheita(app, cliente, relogio, dar_moedas):
    arvore = levar_ate_a_colecao(app, cliente)
    dar_moedas(55)
    assert comprar(cliente, "peconha").status_code == 200
    assert comprar(cliente, "manejo").status_code == 200

    colecao = cliente.get("/api/colecao").get_json()
    assert colecao["arvores"][0]["frutos_maximos"] == 6
    relogio(30)  # tempo de nascer o fruto extra
    resp = colher(cliente, arvore["id"]).get_json()
    assert resp["frutos_colhidos"] == 6
    assert resp["moedas_ganhas"] == 6 * 3  # 2 por fruto + 1 da peconha


# ---------- Melhorias novas: abelhas e mutirão ----------

def criar_arvores(app, quantidade, frutos=5):
    """Coloca árvores direto na coleção do jogador de teste."""
    from app.models import Arvore
    with app.app_context():
        agora = main._agora()
        for _ in range(quantidade):
            db.session.add(Arvore(user_id=1, planta_id="acai", frutos=frutos, atualizado_em=agora))
        db.session.commit()


def test_abelhas_fazem_frutos_nascerem_mais_rapido(app, cliente, relogio, dar_moedas):
    arvore = levar_ate_a_colecao(app, cliente)
    dar_moedas(35)
    assert comprar(cliente, "abelhas").status_code == 200
    colher(cliente, arvore["id"])
    tempo = cliente.get("/api/colecao").get_json()["arvores"][0]["segundos_para_proximo"]
    assert tempo == round(30 * 0.85)  # 26s em vez de 30s
    relogio(25)
    assert colher(cliente, arvore["id"]).status_code == 400
    relogio(1)
    assert colher(cliente, arvore["id"]).get_json()["frutos_colhidos"] == 1


def test_colher_tudo_precisa_do_mutirao(app, cliente):
    criar_arvores(app, 2)
    resp = cliente.post("/api/colecao/colher-tudo")
    assert resp.status_code == 400
    assert "Mutirão" in resp.get_json()["erro"]
    assert resp.get_json()["colecao"]["colher_tudo"] is False
    assert all(a["frutos"] == 5 for a in resp.get_json()["colecao"]["arvores"])


def test_mutirao_colhe_todas_as_arvores_de_uma_vez(app, cliente, relogio, dar_moedas):
    criar_arvores(app, 3)
    criar_arvores(app, 1, frutos=0)  # árvore sem frutos fica de fora
    dar_moedas(60)
    loja = comprar(cliente, "mutirao").get_json()
    assert item(loja["loja"], "mutirao")["preco"] is None  # um nível só
    assert loja["colecao"]["colher_tudo"] is True

    antes = cliente.get("/api/colecao").get_json()["moedas"]
    resp = cliente.post("/api/colecao/colher-tudo")
    assert resp.status_code == 200
    dados = resp.get_json()
    assert (dados["arvores_colhidas"], dados["frutos_colhidos"], dados["moedas_ganhas"]) == (3, 15, 30)
    assert dados["curiosidade"]
    bonus = sum(n["recompensa_moedas"] for n in dados["novidades"])
    assert dados["colecao"]["moedas"] == antes + 30 + bonus
    assert dados["colecao"]["colheitas"] == 3
    assert all(a["frutos"] == 0 for a in dados["colecao"]["arvores"])
    # Cada árvore conta como uma colheita para as conquistas.
    assert any(n["titulo"] == "Conquista: Primeira colheita" for n in dados["novidades"])

    vazio = cliente.post("/api/colecao/colher-tudo")
    assert vazio.status_code == 400
    assert "Nenhuma árvore" in vazio.get_json()["erro"]


def test_colher_tudo_exige_login(app):
    assert app.test_client().post("/api/colecao/colher-tudo").status_code == 302
