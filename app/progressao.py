"""Regras de progressão: experiência (XP), níveis e conquistas.

Cada ação do jogador soma um contador (cliques, colheitas, ...) e gera XP.
O XP total define o nível. Cada conquista é um contador que chegou a uma meta.
Subir de nível e ganhar conquistas dá moedas.

Funções puras (sem Flask nem banco) para ficarem fáceis de testar.
"""


def validar_config(config):
    """Garante que o JSON de progressão está bem formado."""
    xp = config.get("xp_por_acao") or {}
    if not xp or any(not isinstance(v, int) or v < 0 for v in xp.values()):
        raise ValueError("xp_por_acao precisa de valores inteiros >= 0.")

    niveis = config.get("niveis") or []
    if not niveis or niveis[0].get("xp") != 0:
        raise ValueError("O primeiro nível precisa começar em 0 de XP.")
    for anterior, atual in zip(niveis, niveis[1:]):
        if atual["xp"] <= anterior["xp"]:
            raise ValueError("O XP dos níveis precisa crescer.")
    for i, n in enumerate(niveis, start=1):
        if n.get("nivel") != i or not n.get("titulo") or n.get("recompensa_moedas", -1) < 0:
            raise ValueError(f"Nível {i} mal formado.")

    ids = set()
    for c in config.get("conquistas") or []:
        if c.get("id") in ids:
            raise ValueError(f"Conquista repetida: {c.get('id')}.")
        ids.add(c.get("id"))
        if c.get("contador") not in xp:
            raise ValueError(f"Conquista '{c.get('id')}' usa contador desconhecido.")
        if not isinstance(c.get("meta"), int) or c["meta"] <= 0 or c.get("recompensa_moedas", -1) < 0:
            raise ValueError(f"Conquista '{c.get('id')}' com meta ou recompensa inválida.")
        if not c.get("nome") or not c.get("descricao"):
            raise ValueError(f"Conquista '{c.get('id')}' sem nome ou descrição.")


def somar(contadores, xp_por_acao, acoes):
    """Soma as ações aos contadores. Devolve (novos_contadores, xp_ganho).

    `acoes` é {contador: quantidade}; contador desconhecido -> ValueError.
    Quantidades zero ou negativas são ignoradas.
    """
    novos = dict(contadores or {})
    xp = 0
    for nome, quantidade in acoes.items():
        if nome not in xp_por_acao:
            raise ValueError(f"Ação desconhecida: {nome}.")
        if quantidade <= 0:
            continue
        novos[nome] = novos.get(nome, 0) + quantidade
        xp += xp_por_acao[nome] * quantidade
    return novos, xp


def sincronizar(contadores, minimos):
    """Garante que cada contador seja pelo menos o mínimo calculado a partir do que
    está salvo no jogo (árvores, colheitas, melhorias...). Serve para contas criadas
    antes da progressão existir. Devolve (novos_contadores, diferenca), em que a
    diferença é quanto cada contador subiu, para dar o XP correspondente.
    """
    novos = dict(contadores or {})
    diferenca = {}
    for nome, minimo in minimos.items():
        atual = novos.get(nome, 0)
        if minimo > atual:
            diferenca[nome] = minimo - atual
            novos[nome] = minimo
    return novos, diferenca


def nivel_do_xp(niveis, xp):
    """Número do nível (1, 2, ...) para um total de XP."""
    nivel = 1
    for n in niveis:
        if xp >= n["xp"]:
            nivel = n["nivel"]
    return nivel


def niveis_alcancados(niveis, nivel_anterior, xp):
    """Níveis que o jogador acabou de passar (para dar a recompensa de cada um)."""
    atual = nivel_do_xp(niveis, xp)
    return [n for n in niveis if nivel_anterior < n["nivel"] <= atual]


def novas_conquistas(conquistas, contadores, obtidas):
    """Conquistas que bateram a meta e ainda não tinham sido ganhas."""
    return [
        c for c in conquistas
        if c["id"] not in obtidas and (contadores or {}).get(c["contador"], 0) >= c["meta"]
    ]


def resumo_nivel(niveis, xp):
    """Dados para a barra de XP: nível, título, XP no nível e quanto falta."""
    numero = nivel_do_xp(niveis, xp)
    atual = niveis[numero - 1]
    proximo = niveis[numero] if numero < len(niveis) else None
    return {
        "nivel": numero,
        "titulo": atual["titulo"],
        "xp": xp,
        "xp_nivel": atual["xp"],
        "xp_proximo": proximo["xp"] if proximo else None,
        "proximo_titulo": proximo["titulo"] if proximo else None,
    }
