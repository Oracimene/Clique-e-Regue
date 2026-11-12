from datetime import timedelta

import pytest

import app.main as main
from app import create_app, db
from app.models import Jogador, User


@pytest.fixture
def app():
    return create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://"})


@pytest.fixture
def cliente(app):
    cliente = app.test_client()
    cliente.post("/cadastro", data={"username": "jogador", "password": "123456", "confirm": "123456"})
    return cliente


@pytest.fixture
def relogio(monkeypatch):
    """Relógio controlável pelos testes."""
    atual = {"agora": main._agora()}
    monkeypatch.setattr(main, "_agora", lambda: atual["agora"])

    def avancar(segundos):
        atual["agora"] += timedelta(seconds=segundos)

    return avancar


@pytest.fixture
def dar_moedas(app, cliente):
    """Define o saldo de moedas do jogador de teste."""
    def dar(quantidade, username="jogador"):
        with app.app_context():
            user = User.query.filter_by(username=username).first()
            jogador = db.session.get(Jogador, user.id) or Jogador(user_id=user.id, colheitas=0)
            jogador.moedas = quantidade
            db.session.add(jogador)
            db.session.commit()

    return dar
