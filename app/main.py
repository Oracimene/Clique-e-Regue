import json
import math
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, abort, jsonify, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from . import db
from .colheita import ColheitaInvalida, produzir, recompensa, segundos_para_proximo
from .crescimento import AcaoInvalida, aplicar_acao, eh_estagio_final, validar_acao, validar_estagios
from .eventos import RespostaInvalida, corrigir, deve_disparar, proximo_evento, publico
from .eventos import validar_config as validar_eventos
from .loja import CompraInvalida, bonus, custo_da_compra, nivel_maximo, preco, validar_melhorias
from .models import Arvore, Conquista, Jogador, Melhoria, Necessidades, Plantio, Progresso, Tutorial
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
    repor,
    validar_config,
)
from .progressao import niveis_alcancados, nivel_do_xp, novas_conquistas, resumo_nivel, sincronizar, somar
from .progressao import validar_config as validar_progressao
from .tutorial import TutorialInvalido, validar_finalizacao, validar_passos

bp = Blueprint("main", __name__)

_DATA = Path(__file__).parent / "data"
PLANTAS = {p["id"]: p for p in json.loads((_DATA / "plantas.json").read_text(encoding="utf-8"))}
MELHORIAS_LISTA = json.loads((_DATA / "melhorias.json").read_text(encoding="utf-8"))
MELHORIAS = {m["id"]: m for m in MELHORIAS_LISTA}
TUTORIAL = json.loads((_DATA / "tutorial.json").read_text(encoding="utf-8"))
PROGRESSAO = json.loads((_DATA / "progressao.json").read_text(encoding="utf-8"))
XP_POR_ACAO = PROGRESSAO["xp_por_acao"]
NIVEIS_JOGADOR = PROGRESSAO["niveis"]  # níveis de experiência (não confundir com nível de melhoria)
CONQUISTAS = PROGRESSAO["conquistas"]
EVENTOS_CONFIG = json.loads((_DATA / "eventos.json").read_text(encoding="utf-8"))
EVENTOS = EVENTOS_CONFIG["eventos"]
EVENTOS_POR_ID = {e["id"]: e for e in EVENTOS}
PLANTA_INICIAL = "acai"

for _planta in PLANTAS.values():
    validar_estagios(_planta["estagios"])
    validar_config(_planta["necessidades"], _planta["cuidados"])
validar_melhorias(MELHORIAS_LISTA)
validar_passos(TUTORIAL)
validar_progressao(PROGRESSAO)
for _planta in PLANTAS.values():
    validar_eventos(EVENTOS_CONFIG, {n["id"] for n in _planta["necessidades"]})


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
    reducao = _bonus("frutos_mais_rapidos", niveis)
    config["segundos_por_fruto"] = max(1, round(config["segundos_por_fruto"] * (1 - reducao)))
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
        "colher_tudo": _bonus("colher_tudo", niveis) >= 1,
    }


def _marcar_colhida(arvore, agora):
    """Zera os frutos só se a árvore ainda estiver como foi lida: se outra requisição
    colheu no meio do caminho, nada muda. Devolve 1 se colheu, 0 se não."""
    return db.session.execute(
        db.update(Arvore)
        .where(
            Arvore.id == arvore.id,
            Arvore.frutos == arvore.frutos,
            Arvore.atualizado_em == arvore.atualizado_em,
        )
        .values(frutos=0, atualizado_em=agora, colheitas=Arvore.colheitas + 1)
    ).rowcount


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


# ---------- Progressão e eventos ----------

def _progresso_registro():
    registro = db.session.get(Progresso, current_user.id)
    if registro is None:
        registro = Progresso(
            user_id=current_user.id, xp=0, nivel_recompensado=1, contadores={},
            evento_atual=None, eventos_vistos=0, cliques_desde_evento=0,
        )
        db.session.add(registro)
        db.session.flush()
    return registro


def _dar_moedas(quantidade):
    if quantidade > 0:
        db.session.execute(
            db.update(Jogador)
            .where(Jogador.user_id == _jogador().user_id)
            .values(moedas=Jogador.moedas + quantidade)
        )


def _minimos_salvos():
    """Contadores que dá para recalcular a partir do que já está salvo no banco.

    Contas de antes da progressão não tinham contadores; assim elas ganham o XP e as
    conquistas do que já fizeram. Árvores, colheitas, compras e estágios são exatos.
    Frutos e cliques são o mínimo garantido (cada colheita teve pelo menos 1 fruto;
    cada clique dá no máximo 2 de crescimento mais a Terra preta). Cuidados e
    eventos não ficam salvos em outro lugar e não entram aqui.
    """
    uid = current_user.id
    estagios = PLANTAS[PLANTA_INICIAL]["estagios"]
    por_arvore = len(estagios) - 1
    crescimento_por_arvore = sum(e["progresso_necessario"] for e in estagios[:-1])

    arvores = Arvore.query.filter_by(user_id=uid).count()
    colheitas = _jogador().colheitas
    niveis = _niveis()
    plantio = Plantio.query.filter_by(user_id=uid, planta_id=PLANTA_INICIAL).first()
    estagio_atual = min(plantio.estagio, por_arvore) if plantio else 0

    crescimento = arvores * crescimento_por_arvore
    if plantio:
        crescimento += sum(e["progresso_necessario"] for e in estagios[:estagio_atual]) + plantio.progresso
    ganho_maximo = 2 + _bonus("progresso_por_clique", niveis)

    return {
        "arvores": arvores,
        "colheitas": colheitas,
        "frutos": colheitas,
        "compras": sum(niveis.values()),
        "estagios": arvores * por_arvore + estagio_atual,
        "cliques": math.ceil(crescimento / ganho_maximo),
    }


def _registrar(**acoes):
    """Soma as ações do jogador, dá XP e paga níveis e conquistas novos.

    Também acerta os contadores com o que já está salvo no jogo (contas antigas).
    Devolve as novidades (níveis e conquistas ganhos agora) para a tela avisar.
    """
    registro = _progresso_registro()
    registro.contadores, xp = somar(registro.contadores, XP_POR_ACAO, acoes)
    # Depois de somar a ação atual: o que está salvo já inclui o efeito dela.
    registro.contadores, diferenca = sincronizar(registro.contadores, _minimos_salvos())
    xp_recuperado = somar({}, XP_POR_ACAO, diferenca)[1]
    registro.xp += xp + xp_recuperado

    novidades, moedas = [], 0
    if xp_recuperado:
        novidades.append({
            "tipo": "aviso", "icone": "📜",
            "titulo": f"O que você já tinha feito no jogo foi contado: +{xp_recuperado} XP",
            "recompensa_moedas": 0,
        })
    obtidas = {c.conquista_id for c in Conquista.query.filter_by(user_id=current_user.id)}
    for c in novas_conquistas(CONQUISTAS, registro.contadores, obtidas):
        db.session.add(Conquista(user_id=current_user.id, conquista_id=c["id"], obtida_em=_agora()))
        moedas += c["recompensa_moedas"]
        novidades.append({
            "tipo": "conquista", "icone": c["icone"], "titulo": f"Conquista: {c['nome']}",
            "recompensa_moedas": c["recompensa_moedas"],
        })
    for n in niveis_alcancados(NIVEIS_JOGADOR, registro.nivel_recompensado, registro.xp):
        moedas += n["recompensa_moedas"]
        novidades.append({
            "tipo": "nivel", "icone": "⭐", "titulo": f"Nível {n['nivel']}: {n['titulo']}",
            "recompensa_moedas": n["recompensa_moedas"],
        })
    registro.nivel_recompensado = max(registro.nivel_recompensado, nivel_do_xp(NIVEIS_JOGADOR, registro.xp))
    _dar_moedas(moedas)
    return novidades


def _talvez_disparar_evento():
    """Conta um clique e, a cada N cliques, abre o próximo evento educativo."""
    registro = _progresso_registro()
    if registro.evento_atual is not None:
        return None  # já tem um esperando resposta
    registro.cliques_desde_evento += 1
    if not deve_disparar(registro.cliques_desde_evento, EVENTOS_CONFIG["cliques_entre_eventos"], None):
        return None
    evento = proximo_evento(EVENTOS, registro.eventos_vistos)
    registro.evento_atual = evento["id"]
    registro.eventos_vistos += 1
    registro.cliques_desde_evento = 0
    return publico(evento)


def _progresso():
    registro = _progresso_registro()
    obtidas = {c.conquista_id for c in Conquista.query.filter_by(user_id=current_user.id)}
    contadores = registro.contadores or {}
    evento = EVENTOS_POR_ID.get(registro.evento_atual)
    return {
        **resumo_nivel(NIVEIS_JOGADOR, registro.xp),
        "moedas": _jogador().moedas,
        "conquistas": [
            {
                "id": c["id"],
                "nome": c["nome"],
                "icone": c["icone"],
                "descricao": c["descricao"],
                "meta": c["meta"],
                "atual": min(contadores.get(c["contador"], 0), c["meta"]),
                "obtida": c["id"] in obtidas,
                "recompensa_moedas": c["recompensa_moedas"],
            }
            for c in CONQUISTAS
        ],
        "evento": publico(evento) if evento else None,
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
    plantio = _plantio_atual()
    # Antes de montar a tela: conta o que contas antigas já tinham feito
    # (pode pagar moedas de conquistas e níveis).
    novidades = _registrar()
    estado = _estado(plantio)
    colecao = _colecao()
    loja = _loja()
    progresso = _progresso()
    db.session.commit()
    return render_template(
        "jogo.html",
        planta=PLANTAS[PLANTA_INICIAL],
        estado=estado,
        colecao=colecao,
        loja=loja,
        tutorial=_tutorial(),
        progresso=progresso,
        novidades=novidades,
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
    novidades = _registrar(cliques=1, estagios=int(avancou), arvores=int(nova_arvore is not None))
    evento = _talvez_disparar_evento()
    estado = _estado(plantio, agora, niveis)
    progresso = _progresso()
    db.session.commit()
    return jsonify(
        avancou=avancou,
        ganho=1 + bonus_total,
        nova_arvore=nova_arvore is not None,
        estado=estado,
        evento=evento,
        novidades=novidades,
        progresso=progresso,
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
    novidades = _registrar(cuidados=1)
    estado = _estado(plantio, agora, niveis)
    progresso = _progresso()
    db.session.commit()
    return jsonify(estado=estado, novidades=novidades, progresso=progresso)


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

    if _marcar_colhida(arvore, agora) != 1:
        db.session.rollback()
        return jsonify(erro="Essa colheita já foi realizada.", colecao=_colecao()), 409

    jogador = _jogador()
    db.session.execute(
        db.update(Jogador)
        .where(Jogador.user_id == jogador.user_id)
        .values(moedas=Jogador.moedas + moedas, colheitas=Jogador.colheitas + 1)
    )
    novidades = _registrar(colheitas=1, frutos=frutos)
    db.session.commit()
    db.session.expire_all()

    total = _jogador().colheitas
    curiosidades = config["curiosidades"]
    return jsonify(
        frutos_colhidos=frutos,
        moedas_ganhas=moedas,
        curiosidade=curiosidades[(total - 1) % len(curiosidades)],
        colecao=_colecao(),
        novidades=novidades,
        progresso=_progresso(),
    )


@bp.route("/api/colecao/colher-tudo", methods=["POST"])
@login_required
def colher_tudo():
    """Melhoria Mutirão da colheita: colhe todas as árvores que têm frutos de uma vez."""
    niveis = _niveis()
    if _bonus("colher_tudo", niveis) < 1:
        return jsonify(
            erro="Compre o Mutirão da colheita na loja para colher todas as árvores de uma vez.",
            colecao=_colecao(),
        ), 400

    agora = _agora()
    arvores_colhidas = frutos_colhidos = moedas = 0
    configs = {}
    for arvore in Arvore.query.filter_by(user_id=current_user.id).order_by(Arvore.id).all():
        config = configs.setdefault(arvore.planta_id, _config_colheita(arvore.planta_id, niveis))
        frutos, _ = produzir(
            arvore.frutos, arvore.atualizado_em, agora,
            config["frutos_maximos"], config["segundos_por_fruto"],
        )
        if frutos <= 0 or _marcar_colhida(arvore, agora) != 1:
            continue  # sem frutos, ou já colhida por outra requisição
        arvores_colhidas += 1
        frutos_colhidos += frutos
        moedas += recompensa(frutos, config["moedas_por_fruto"])

    if arvores_colhidas == 0:
        db.session.rollback()
        return jsonify(erro="Nenhuma árvore tem frutos para colher agora.", colecao=_colecao()), 400

    db.session.execute(
        db.update(Jogador)
        .where(Jogador.user_id == _jogador().user_id)
        .values(moedas=Jogador.moedas + moedas, colheitas=Jogador.colheitas + arvores_colhidas)
    )
    novidades = _registrar(colheitas=arvores_colhidas, frutos=frutos_colhidos)
    db.session.commit()
    db.session.expire_all()

    curiosidades = PLANTAS[PLANTA_INICIAL]["colheita"]["curiosidades"]
    return jsonify(
        arvores_colhidas=arvores_colhidas,
        frutos_colhidos=frutos_colhidos,
        moedas_ganhas=moedas,
        curiosidade=curiosidades[(_jogador().colheitas - 1) % len(curiosidades)],
        colecao=_colecao(),
        novidades=novidades,
        progresso=_progresso(),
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

    novidades = _registrar(compras=1) if pago == 1 and subiu == 1 else []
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
        novidades=novidades,
        progresso=_progresso(),
    )


# ---------- API: progressão e eventos ----------

@bp.route("/api/progresso")
@login_required
def progresso():
    novidades = _registrar()
    dados = _progresso()
    db.session.commit()
    return jsonify({**dados, "novidades": novidades})


@bp.route("/api/eventos/responder", methods=["POST"])
@login_required
def evento_responder():
    """Resposta da pergunta do evento educativo que está aberto."""
    dados = _corpo_json()
    registro = _progresso_registro()
    evento = EVENTOS_POR_ID.get(registro.evento_atual)

    def recusar(mensagem, codigo):
        resposta = _progresso()
        db.session.commit()
        return jsonify(erro=mensagem, progresso=resposta), codigo

    if evento is None:
        return recusar("Não há nenhum evento esperando resposta agora.", 400)
    if dados.get("evento") != evento["id"]:
        return recusar("Esse evento já foi respondido ou mudou.", 409)
    try:
        acertou = corrigir(evento, dados.get("resposta"))
    except RespostaInvalida as erro:
        return recusar(str(erro), 400)

    # Fecha o evento só se ele ainda está aberto: duas respostas ao mesmo tempo
    # não pagam a recompensa duas vezes.
    fechou = db.session.execute(
        db.update(Progresso)
        .where(Progresso.user_id == current_user.id, Progresso.evento_atual == evento["id"])
        .values(evento_atual=None)
    ).rowcount
    if fechou != 1:
        db.session.rollback()
        return recusar("Esse evento já foi respondido.", 409)

    plantio = _plantio_atual()
    agora, niveis = _agora(), _niveis()
    if acertou:
        _dar_moedas(evento["recompensa_moedas"])
        if evento["efeito"]:
            registro_necessidades = _necessidades(plantio, agora, niveis)
            registro_necessidades.valores = repor(
                registro_necessidades.valores, evento["efeito"], PLANTAS[plantio.planta_id]["necessidades"]
            )
    novidades = _registrar(eventos_respondidos=1, eventos_acertados=int(acertou))
    estado = _estado(plantio, agora, niveis)
    progresso = _progresso()
    db.session.commit()
    return jsonify(
        acertou=acertou,
        correta=evento["correta"],
        explicacao=evento["explicacao"],
        recompensa_moedas=evento["recompensa_moedas"] if acertou else 0,
        efeito=evento["efeito"] if acertou else {},
        novidades=novidades,
        progresso=progresso,
        estado=estado,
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
