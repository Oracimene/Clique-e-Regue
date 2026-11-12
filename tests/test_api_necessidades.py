from app import db
from app.models import Necessidades, Plantio


def clicar(cliente):
    return cliente.post("/api/plantio/acao", json={"acao": "clicar"})


def cuidar(cliente, cuidado):
    return cliente.post("/api/plantio/cuidado", json={"cuidado": cuidado})


def definir(app, **valores):
    with app.app_context():
        registro = db.session.get(Necessidades, Plantio.query.first().id)
        registro.valores = {**registro.valores, **valores}
        db.session.commit()


def valores(estado):
    return {n["id"]: n["valor"] for n in estado["necessidades"]}


def test_planta_comeca_com_necessidades_cheias(cliente):
    estado = cliente.get("/api/plantio").get_json()
    assert valores(estado) == {"agua": 100, "luz": 100, "nutrientes": 100}
    assert estado["bem_cuidada"] is True
    assert [c["id"] for c in estado["cuidados"]] == ["regar", "luz", "adubar"]


def test_tela_do_jogo_mostra_necessidades_e_cuidados(cliente):
    html = cliente.get("/jogo").get_data(as_text=True)
    for texto in ["necessidades", "Regar", "Ajustar luz", "Adubar"]:
        assert texto in html


def test_necessidades_caem_com_o_tempo_e_persistem(cliente, relogio):
    cliente.get("/api/plantio")
    relogio(60)
    assert valores(cliente.get("/api/plantio").get_json()) == {"agua": 96, "luz": 97, "nutrientes": 98}


def test_clique_consome_necessidades(cliente):
    estado = clicar(cliente).get_json()["estado"]
    assert valores(estado) == {"agua": 98.5, "luz": 99, "nutrientes": 99.2}


def test_sem_bonus_quando_nao_esta_bem_cuidada(app, cliente):
    cliente.get("/api/plantio")
    definir(app, agua=50)
    resp = clicar(cliente).get_json()
    assert resp["ganho"] == 1
    assert resp["estado"]["progresso"] == 1


def test_necessidade_zerada_impede_crescer_e_avisa(app, cliente):
    cliente.get("/api/plantio")
    definir(app, agua=0)
    resp = clicar(cliente)
    assert resp.status_code == 400
    assert "sede" in resp.get_json()["erro"]
    assert resp.get_json()["estado"]["progresso"] == 0
    # Depois de regar, volta a crescer.
    assert cuidar(cliente, "regar").status_code == 200
    assert clicar(cliente).status_code == 200


def test_cuidar_repoe_e_entra_em_recarga(app, cliente, relogio):
    cliente.get("/api/plantio")
    definir(app, luz=20)
    resp = cuidar(cliente, "luz")
    assert resp.status_code == 200
    estado = resp.get_json()["estado"]
    assert valores(estado)["luz"] == 60
    assert next(c for c in estado["cuidados"] if c["id"] == "luz")["restante"] == 6

    repetido = cuidar(cliente, "luz")
    assert repetido.status_code == 400
    assert "Espere" in repetido.get_json()["erro"]
    assert valores(repetido.get_json()["estado"])["luz"] == 60

    relogio(6)
    assert cuidar(cliente, "luz").status_code == 200


def test_cuidado_com_necessidade_cheia_e_recusado_sem_gastar_recarga(cliente):
    resp = cuidar(cliente, "adubar")
    assert resp.status_code == 400
    assert "excesso" in resp.get_json()["erro"]
    assert all(c["restante"] == 0 for c in resp.get_json()["estado"]["cuidados"])


def test_cuidado_invalido_retorna_400(cliente):
    for corpo in [{"cuidado": "molhar"}, {}, {"cuidado": None}, ["regar"], {"cuidado": 3}]:
        assert cliente.post("/api/plantio/cuidado", json=corpo).status_code == 400
    assert cliente.post("/api/plantio/cuidado", data="regar").status_code == 400


def test_necessidades_sao_de_cada_jogador(app, cliente):
    cliente.get("/api/plantio")
    definir(app, agua=0)
    outro = app.test_client()
    outro.post("/cadastro", data={"username": "outro", "password": "123456", "confirm": "123456"})
    assert valores(outro.get("/api/plantio").get_json())["agua"] == 100
