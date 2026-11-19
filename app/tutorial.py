"""Regras do tutorial inicial.

O tutorial aparece na primeira vez que o jogador entra no jogo. Ele termina
de dois jeitos: concluído (chegou ao último passo) ou pulado (em qualquer passo).

Funções puras (sem Flask nem banco) para ficarem fáceis de testar.
"""

ACOES = {"concluir", "pular"}
ABAS = {None, "vaso", "colecao", "loja"}
ESPERAS = {None, "clique_planta"}


class TutorialInvalido(ValueError):
    """Pedido de finalização do tutorial que não faz sentido."""


def validar_passos(passos):
    """Garante que os passos do JSON estão bem formados."""
    if len(passos) < 2:
        raise ValueError("O tutorial precisa de pelo menos dois passos.")
    ids = [p.get("id") for p in passos]
    if len(set(ids)) != len(ids):
        raise ValueError("Ids de passos do tutorial repetidos.")
    for p in passos:
        if not p.get("titulo") or not p.get("texto"):
            raise ValueError(f"Passo '{p.get('id')}' sem título ou texto.")
        if p.get("alvo") is not None and not isinstance(p["alvo"], str):
            raise ValueError(f"Passo '{p.get('id')}' com alvo inválido.")
        if p.get("aba") not in ABAS or p.get("espera") not in ESPERAS:
            raise ValueError(f"Passo '{p.get('id')}' com aba ou espera desconhecida.")
        if p.get("espera") and not p.get("alvo"):
            raise ValueError(f"Passo '{p.get('id')}' espera uma ação mas não destaca nada.")
    if passos[-1].get("espera"):
        raise ValueError("O último passo não pode esperar uma ação.")


def validar_finalizacao(acao, passo, total):
    """Confere o pedido e devolve o status a gravar ("concluido" ou "pulado").

    - `acao` precisa ser "concluir" ou "pular".
    - `passo` é o índice (0, 1, ...) em que o jogador estava.
    - Só dá para concluir no último passo; pular vale em qualquer um.
    """
    if not isinstance(acao, str) or acao not in ACOES:
        raise TutorialInvalido("Ação inválida.")
    if isinstance(passo, bool) or not isinstance(passo, int) or not 0 <= passo < total:
        raise TutorialInvalido("Passo inválido.")
    if acao == "concluir":
        if passo != total - 1:
            raise TutorialInvalido("O tutorial só pode ser concluído no último passo.")
        return "concluido"
    return "pulado"
