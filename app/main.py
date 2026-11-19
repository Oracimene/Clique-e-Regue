import json
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, abort, jsonify, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from . import db
from .colheita import ColheitaInvalida, produzir, recompensa, segundos_para_proximo
from .crescimento import AcaoInvalida, aplicar_acao, eh_estagio_final, validar_acao, validar_estagios
from .loja import CompraInvalida, bonus, custo_da_compra, nivel_maximo, preco, validar_melhorias
from .models import Arvore, Jogador, Melhoria, Necessidades, Plantio, Tutorial
from .necessidades import (
    BAIXO,
    BEM_CUIDADA,
    CuidadoInvalido,
    PlantaPrecisaDeCuidado,
    bem_cuidada,
    cheias,
    crescer,
    cuidar,
    decair,
    normalizar,
    perda_por_minuto,
    recarga_restante,
    validar_config,
)
from .tutorial import TutorialInvalido, validar_finalizacao, validar_passos

bp = Blueprint("main", __name__)

_DATA = Path(__file__).parent / "data"
PLANTAS = {p["id"]: p for p in json.loads((_DATA / "plantas.json").read_text(encoding="utf-8"))}
MELHORIAS_LISTA = json.loads((_DATA / "melhorias.json").read_text(encoding="utf-8"))
MELHORIAS = {m["id"]: m for m in MELHORIAS_LISTA}
TUTORIAL = json.loads((_DATA / "tutorial.json").read_text(encoding="utf-8"))
PLANTA_INICIAL = "acai"

for _planta in PLANTAS.values():
    validar_estagios(_planta["estagios"])
    validar_config(_planta["necessidades"], _planta["cuidados"])
validar_melhorias(MELHORIAS_LISTA)
validar_passos(TUTORIAL)


def _agora():
    """Hora atual em UTC sem fuso (o SQLite não guarda fuso)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _jogador():
    jogador = db.session.get(Jogador, current_user.id)
    if jogador is None:
        jogador = Jogador(user_id=current_user.id, moedas=0, colheitas=0)
        db.session.add(jogador)
        db.session.flush()
    return jogador


# ---------- Melhorias ----------

def _niveis():
    """{melhoria_id: nivel} do jogador atual."""
    return {m.melhoria_id: m.nivel for m in Melhoria.query.filter_by(user_id=current_user.id)}


def _bonus(efeito, niveis=None):
    return bonus(MELHORIAS_LISTA, _niveis() if niveis is None else niveis, efeito)


def _economia(niveis=None):
    return {"agua": _bonus("economia_agua", niveis)}


def _config_colheita(planta_id, niveis=None):
    """Regras de colheita da planta já somadas às melhorias do jogador."""
    niveis = _niveis() if niveis is None else niveis
    config = dict(PLANTAS[planta_id]["colheita"])
    config["frutos_maximos"] += _bonus("frutos_maximos", niveis)
    config["moedas_por_fruto"] += _bonus("moedas_por_fruto", niveis)
    return config


# ---------- Necessidades ----------

def _necessidades(plantio, agora, niveis=None):
    """Busca (ou cria cheias) as necessidades do plantio, já descontado o tempo que passou."""
    planta = PLANTAS[plantio.planta_id]
    registro = db.session.get(Necessidades, plantio.id)
    if registro is None:
        registro = Necessidades(
            plantio_id=plantio.id, valores=cheias(planta["necessidades"]), atualizado_em=agora, recargas={}
        )
        db.session.add(registro)
        db.session.flush()
        return registro
    registro.valores = decair(
        registro.valores, registro.atualizado_em, agora, planta["necessidades"], _economia(niveis)
    )
    registro.atualizado_em = agora
    return registro


def _ultimo_uso(registro, cuidado_id):
    valor = (registro.recargas or {}).get(cuidado_id)
    try:
        return datetime.fromisoformat(valor) if valor else None
    except (TypeError, ValueError):
        return None


def _reiniciar_necessidades(plantio, agora):
    registro = db.session.get(Necessidades, plantio.id)
    if registro is not None:
        registro.valores = cheias(PLANTAS[plantio.planta_id]["necessidades"])
        registro.atualizado_em = agora
        registro.recargas = {}


# ---------- Plantio ----------

def _transferir_se_pronto(plantio):
    """Quando a planta chega à produção de frutos, ela vai para a coleção
    (já com a primeira safra pronta) e o vaso recebe uma nova semente."""
    estagios = PLANTAS[plantio.planta_id]["estagios"]
    if not eh_estagio_final(estagios, plantio.estagio):
        return None
    agora = _agora()
    arvore = Arvore(
        user_id=plantio.user_id,
        planta_id=plantio.planta_id,
        frutos=_config_colheita(plantio.planta_id)["frutos_maximos"],
        atualizado_em=agora,
    )
    db.session.add(arvore)
    plantio.estagio, plantio.progresso = 0, 0
    _reiniciar_necessidades(plantio, agora)
    db.session.flush()
    return arvore


def _plantio_atual():
    """Busca o plantio do jogador; na primeira vez, ele começa como semente."""
    plantio = Plantio.query.filter_by(user_id=current_user.id, planta_id=PLANTA_INICIAL).first()
    if plantio is None:
        plantio = Plantio(user_id=current_user.id, planta_id=PLANTA_INICIAL, estagio=0, progresso=0)
        db.session.add(plantio)
        db.session.commit()
    elif _transferir_se_pronto(plantio):  # plantios antigos que pararam na fase final
        db.session.commit()
    return plantio


def _estado(plantio, agora=None, niveis=None):
    agora = agora or _agora()
    niveis = _niveis() if niveis is None else niveis
    planta = PLANTAS[plantio.planta_id]
    estagios = planta["estagios"]
    atual = estagios[plantio.estagio]
    registro = _necessidades(plantio, agora, niveis)
    valores = normalizar(registro.valores, planta["necessidades"])
    economia = _economia(niveis)
    cuidada = bem_cuidada(valores)
    return {
        "estagio_indice": plantio.estagio,
        "total_estagios": len(estagios),
        "estagio": {
            "id": atual["id"],
            "nome": atual["nome"],
            "descricao": atual["descricao"],
            "imagem": url_for("static", filename=atual["imagem"]),
        },
        "progresso": plantio.progresso,
        "necessario": atual["progresso_necessario"],
        "final": eh_estagio_final(estagios, plantio.estagio),
        "necessidades": [
            {
                "id": n["id"],
                "nome": n["nome"],
                "icone": n["icone"],
                "valor": round(valores[n["id"]], 1),
                "perda_por_minuto": perda_por_minuto(n, economia),
            }
            for n in planta["necessidades"]
        ],
        "cuidados": [
            {
                "id": c["id"],
                "nome": c["nome"],
                "icone": c["icone"],
                "necessidade": c["necessidade"],
                "recarga_segundos": c["recarga_segundos"],
                "restante": recarga_restante(_ultimo_uso(registro, c["id"]), agora, c["recarga_segundos"]),
            }
            for c in planta["cuidados"]
        ],
        "bem_cuidada": cuidada,
        "ganho_por_clique": 1 + _bonus("progresso_por_clique", niveis) + (1 if cuidada else 0),
        "limites": {"bem_cuidada": BEM_CUIDADA, "baixo": BAIXO},
    }


# ---------- Coleção ----------

def _arvore_publica(arvore, numero, agora, niveis):
    config = _config_colheita(arvore.planta_id, niveis)
    maximo, intervalo = config["frutos_maximos"], config["segundos_por_fruto"]
    frutos, atualizado_em = produzir(arvore.frutos, arvore.atualizado_em, agora, maximo, intervalo)
    imagem = config["imagem_com_frutos"] if frutos > 0 else config["imagem_sem_frutos"]
    return {
        "id": arvore.id,
        "nome": f"{config['nome_arvore']} #{numero}",
        "frutos": frutos,
        "frutos_maximos": maximo,
        "segundos_para_proximo": segundos_para_proximo(frutos, atualizado_em, agora, maximo, intervalo),
        "colheitas": arvore.colheitas,
        "imagem": url_for("static", filename=imagem),
    }


def _colecao():
    jogador = _jogador()
    arvores = Arvore.query.filter_by(user_id=current_user.id).order_by(Arvore.id).all()
    agora = _agora()
    niveis = _niveis()
    return {
        "moedas": jogador.moedas,
        "colheitas": jogador.colheitas,
        "arvores": [_arvore_publica(a, i, agora, niveis) for i, a in enumerate(arvores, start=1)],
    }


# ---------- Loja ----------

def _loja():
    niveis = _niveis()
    return {
        "moedas": _jogador().moedas,
        "melhorias": [
            {
                "id": m["id"],
                "nome": m["nome"],
                "icone": m["icone"],
                "descricao": m["descricao"],
                "educativo": m["educativo"],
                "nivel": niveis.get(m["id"], 0),
                "nivel_maximo": nivel_maximo(m),
                "preco": preco(m, niveis.get(m["id"], 0)),
            }
            for m in MELHORIAS_LISTA
        ],
    }


# ---------- Tutorial ----------

def _tutorial():
    """Passos do tutorial e se ele ainda precisa abrir sozinho para este jogador."""
    return {
        "passos": TUTORIAL,
        "pendente": db.session.get(Tutorial, current_user.id) is None,
    }


# ---------- Páginas ----------

@bp.route("/")
@login_required
def menu():
    return render_template("menu.html")


@bp.route("/opcoes")
@login_required
def opcoes():
    return render_template("opcoes.html")


@bp.route("/creditos")
@login_required
def creditos():
    return render_template("creditos.html")


@bp.route("/jogo")
@login_required
def jogo():
    estado = _estado(_plantio_atual())
    colecao = _colecao()
    loja = _loja()
    db.session.commit()
    return render_template(
        "jogo.html",
        planta=PLANTAS[PLANTA_INICIAL],
        estado=estado,
        colecao=colecao,
        loja=loja,
        tutorial=_tutorial(),
    )


# ---------- API: plantio ----------

@bp.route("/api/plantio")
@login_required
def plantio():
    estado = _estado(_plantio_atual())
    db.session.commit()
    return jsonify(estado)


def _corpo_json():
    dados = request.get_json(silent=True)
    return dados if isinstance(dados, dict) else {}


@bp.route("/api/plantio/acao", methods=["POST"])
@login_required
def plantio_acao():
    """Clique na planta: ela usa água, luz e nutrientes para crescer."""
    plantio = _plantio_atual()
    acao = _corpo_json().get("acao")
    planta = PLANTAS[plantio.planta_id]
    agora, niveis = _agora(), _niveis()

    try:
        validar_acao(planta["estagios"], plantio.estagio, acao)
        registro = _necessidades(plantio, agora, niveis)
        valores, bonus_cuidado = crescer(registro.valores, planta["necessidades"], _economia(niveis))
    except (AcaoInvalida, PlantaPrecisaDeCuidado) as erro:
        estado = _estado(plantio, agora, niveis)
        db.session.commit()
        return jsonify(erro=str(erro), estado=estado), 400

    bonus_total = bonus_cuidado + _bonus("progresso_por_clique", niveis)
    estagio, progresso, avancou = aplicar_acao(
        planta["estagios"], plantio.estagio, plantio.progresso, acao, bonus_total
    )
    registro.valores = valores
    plantio.estagio, plantio.progresso = estagio, progresso
    nova_arvore = _transferir_se_pronto(plantio)
    estado = _estado(plantio, agora, niveis)
    db.session.commit()
    return jsonify(
        avancou=avancou,
        ganho=1 + bonus_total,
        nova_arvore=nova_arvore is not None,
        estado=estado,
    )


@bp.route("/api/plantio/cuidado", methods=["POST"])
@login_required
def plantio_cuidado():
    """Ações de cuidado: regar, ajustar a luz e adubar."""
    plantio = _plantio_atual()
    cuidado_id = _corpo_json().get("cuidado")
    planta = PLANTAS[plantio.planta_id]
    agora, niveis = _agora(), _niveis()
    registro = _necessidades(plantio, agora, niveis)

    ultimo = _ultimo_uso(registro, cuidado_id) if isinstance(cuidado_id, str) else None
    try:
        valores = cuidar(registro.valores, cuidado_id, planta["cuidados"], planta["necessidades"], ultimo, agora)
    except CuidadoInvalido as erro:
        estado = _estado(plantio, agora, niveis)
        db.session.commit()
        return jsonify(erro=str(erro), estado=estado), 400

    registro.valores = valores
    registro.recargas = {**(registro.recargas or {}), cuidado_id: agora.isoformat()}
    estado = _estado(plantio, agora, niveis)
    db.session.commit()
    return jsonify(estado=estado)


# ---------- API: coleção ----------

@bp.route("/api/colecao")
@login_required
def colecao():
    dados = _colecao()
    db.session.commit()
    return jsonify(dados)


@bp.route("/api/colecao/<int:arvore_id>/colher", methods=["POST"])
@login_required
def colher(arvore_id):
    arvore = Arvore.query.filter_by(id=arvore_id, user_id=current_user.id).first()
    if arvore is None:
        abort(404)

    config = _config_colheita(arvore.planta_id)
    agora = _agora()
    frutos, _ = produzir(
        arvore.frutos, arvore.atualizado_em, agora,
        config["frutos_maximos"], config["segundos_por_fruto"],
    )

    try:
        moedas = recompensa(frutos, config["moedas_por_fruto"])
    except ColheitaInvalida as erro:
        return jsonify(erro=str(erro), colecao=_colecao()), 400

    # Só colhe se a árvore ainda estiver como foi lida: se outra requisição
    # colheu no meio do caminho, nada é alterado e a colheita repetida é recusada.
    colhida = db.session.execute(
        db.update(Arvore)
        .where(
            Arvore.id == arvore.id,
            Arvore.frutos == arvore.frutos,
            Arvore.atualizado_em == arvore.atualizado_em,
        )
        .values(frutos=0, atualizado_em=agora, colheitas=Arvore.colheitas + 1)
    ).rowcount
    if colhida != 1:
        db.session.rollback()
        return jsonify(erro="Essa colheita já foi realizada.", colecao=_colecao()), 409

    jogador = _jogador()
    db.session.execute(
        db.update(Jogador)
        .where(Jogador.user_id == jogador.user_id)
        .values(moedas=Jogador.moedas + moedas, colheitas=Jogador.colheitas + 1)
    )
    db.session.commit()
    db.session.expire_all()

    total = _jogador().colheitas
    curiosidades = config["curiosidades"]
    return jsonify(
        frutos_colhidos=frutos,
        moedas_ganhas=moedas,
        curiosidade=curiosidades[(total - 1) % len(curiosidades)],
        colecao=_colecao(),
    )


# ---------- API: loja ----------

@bp.route("/api/loja")
@login_required
def loja():
    dados = _loja()
    db.session.commit()
    return jsonify(dados)


@bp.route("/api/loja/<melhoria_id>/comprar", methods=["POST"])
@login_required
def comprar(melhoria_id):
    melhoria = MELHORIAS.get(melhoria_id)
    if melhoria is None:
        abort(404)

    # Fecha a conta das necessidades com a regra antiga antes de a melhoria mudar o consumo.
    _estado(_plantio_atual())
    jogador = _jogador()
    registro = Melhoria.query.filter_by(user_id=current_user.id, melhoria_id=melhoria_id).first()
    nivel = registro.nivel if registro else 0

    try:
        custo = custo_da_compra(melhoria, nivel, jogador.moedas)
    except CompraInvalida as erro:
        dados = _loja()
        db.session.commit()
        return jsonify(erro=str(erro), loja=dados), 400

    # Desconta só se o saldo ainda cobre o preço e o nível ainda é o que foi lido:
    # duas compras ao mesmo tempo não gastam moedas que não existem.
    pago = db.session.execute(
        db.update(Jogador)
        .where(Jogador.user_id == jogador.user_id, Jogador.moedas >= custo)
        .values(moedas=Jogador.moedas - custo)
    ).rowcount
    if registro is None:
        db.session.add(Melhoria(user_id=current_user.id, melhoria_id=melhoria_id, nivel=1))
        subiu = 1
    else:
        subiu = db.session.execute(
            db.update(Melhoria)
            .where(Melhoria.id == registro.id, Melhoria.nivel == nivel)
            .values(nivel=nivel + 1)
        ).rowcount

    try:
        if pago != 1 or subiu != 1:
            raise IntegrityError("compra concorrente", None, None)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(erro="Essa compra já foi feita ou o saldo mudou. Tente de novo.", loja=_loja()), 409

    db.session.expire_all()
    return jsonify(
        comprada=melhoria["nome"],
        nivel=nivel + 1,
        loja=_loja(),
        colecao=_colecao(),
        estado=_estado(_plantio_atual()),
    )


# ---------- API: tutorial ----------

@bp.route("/api/tutorial")
@login_required
def tutorial():
    return jsonify(_tutorial())


@bp.route("/api/tutorial", methods=["POST"])
@login_required
def tutorial_finalizar():
    """Grava que o jogador concluiu ou pulou o tutorial, para ele não abrir sozinho de novo.

    Rever o tutorial pelo botão ❔ e terminar de novo só atualiza o registro.
    """
    dados = _corpo_json()
    try:
        status = validar_finalizacao(dados.get("acao"), dados.get("passo"), len(TUTORIAL))
    except TutorialInvalido as erro:
        return jsonify(erro=str(erro), tutorial=_tutorial()), 400

    registro = db.session.get(Tutorial, current_user.id) or Tutorial(user_id=current_user.id)
    registro.status, registro.passo, registro.finalizado_em = status, dados["passo"], _agora()
    db.session.add(registro)
    try:
        db.session.commit()
    except IntegrityError:
        # Duas abas terminaram ao mesmo tempo: a outra já gravou, o resultado é o mesmo.
        db.session.rollback()
    return jsonify(status=status, tutorial=_tutorial())


# ---------- API: enciclopédia ----------

@bp.route("/api/enciclopedia/<planta_id>")
@login_required
def enciclopedia(planta_id):
    planta = PLANTAS.get(planta_id)
    if planta is None:
        abort(404)
    return jsonify(planta)
