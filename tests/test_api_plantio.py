
def clicar(cliente, acao="clicar"):
    return cliente.post("/api/plantio/acao", json={"acao": acao})


def cuidar(cliente, cuidado):
    return cliente.post("/api/plantio/cuidado", json={"cuidado": cuidado})


def test_planta_comeca_como_semente(cliente):
    estado = cliente.get("/api/plantio").get_json()
    assert estado["estagio"]["id"] == "semente"
    assert estado["progresso"] == 0
    assert estado["estagio_indice"] == 0


def test_tela_do_jogo_mostra_estagio_atual(cliente):
    html = cliente.get("/jogo").get_data(as_text=True)
    assert "Semente" in html
    assert "img/acai/1-semente.svg" in html


def test_clicar_aumenta_progresso_e_persiste(cliente):
    resp = clicar(cliente)
    assert resp.status_code == 200
    # Planta começa bem cuidada: o clique vale 1 + 1 de bônus.
    assert resp.get_json()["ganho"] == 2
    assert resp.get_json()["estado"]["progresso"] == 2
    assert cliente.get("/api/plantio").get_json()["progresso"] == 2


def test_acao_invalida_retorna_400_sem_crescer(cliente):
    for corpo in [{"acao": "pular_estagio"}, {"acao": "regar"}, {}, ["clicar"], {"acao": None}]:
        resp = cliente.post("/api/plantio/acao", json=corpo)
        assert resp.status_code == 400
    resp = cliente.post("/api/plantio/acao", data="clicar")  # sem JSON
    assert resp.status_code == 400
    assert cliente.get("/api/plantio").get_json()["progresso"] == 0


def test_ciclo_completo_leva_arvore_para_colecao(app, cliente, relogio):
    vistos = ["semente"]
    for _ in range(1000):
        resp = clicar(cliente)
        if resp.status_code == 400:  # alguma necessidade acabou: cuida de tudo e segue
            relogio(15)
            for cuidado in ("regar", "luz", "adubar"):
                cuidar(cliente, cuidado)
            continue
        resp = resp.get_json()
        novo = resp["estado"]
        assert novo["progresso"] <= novo["necessario"]
        if resp["nova_arvore"]:
            break
        if resp["avancou"]:
            vistos.append(novo["estagio"]["id"])
    else:
        raise AssertionError("A planta nunca chegou à produção de frutos")

    assert vistos == ["semente", "germinacao", "muda", "jovem", "adulto"]
    # O vaso recebe uma nova semente, com as necessidades cheias de novo.
    assert novo["estagio"]["id"] == "semente"
    assert all(n["valor"] == 100 for n in novo["necessidades"])
    assert all(c["restante"] == 0 for c in novo["cuidados"])
    assert len(cliente.get("/api/colecao").get_json()["arvores"]) == 1


def test_api_exige_login(app):
    cliente = app.test_client()
    assert cliente.post("/api/plantio/acao", json={"acao": "clicar"}).status_code == 302
    assert cliente.post("/api/plantio/cuidado", json={"cuidado": "regar"}).status_code == 302
