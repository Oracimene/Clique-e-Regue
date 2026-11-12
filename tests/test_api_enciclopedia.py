def test_enciclopedia_traz_conteudo_educativo(cliente):
    resp = cliente.get("/api/enciclopedia/acai")
    assert resp.status_code == 200
    planta = resp.get_json()
    assert planta["nome"] == "Açaí"
    assert planta["nome_cientifico"] == "Euterpe oleracea"
    assert planta["descricao"] and planta["curiosidade_cultural"]
    assert len(planta["como_plantar"]) >= 3
    assert len(planta["estagios"]) == 6
    assert all(n["descricao"] for n in planta["necessidades"])


def test_enciclopedia_de_planta_inexistente_e_404(cliente):
    assert cliente.get("/api/enciclopedia/manga").status_code == 404


def test_enciclopedia_exige_login(app):
    assert app.test_client().get("/api/enciclopedia/acai").status_code == 302


def test_tela_do_jogo_tem_livro_da_enciclopedia(cliente):
    html = cliente.get("/jogo").get_data(as_text=True)
    assert 'id="abrir-livro"' in html and 'id="modal-livro"' in html
