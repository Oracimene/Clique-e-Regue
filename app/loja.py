"""Regras da loja de melhorias.

Cada melhoria tem níveis com preços crescentes e um efeito que soma
`valor_por_nivel` a cada nível comprado.

Funções puras (sem Flask nem banco) para ficarem fáceis de testar.
"""

EFEITOS = {
    "progresso_por_clique", "economia_agua", "moedas_por_fruto", "frutos_maximos",
    "frutos_mais_rapidos", "colher_tudo",
}
# Efeitos que são uma porcentagem: somando todos os níveis, precisam ficar abaixo de 100%.
PORCENTAGENS = {"economia_agua", "frutos_mais_rapidos"}


class CompraInvalida(ValueError):
    """Compra que não pode ser realizada."""


def validar_melhorias(melhorias):
    ids = [m.get("id") for m in melhorias]
    if len(set(ids)) != len(ids):
        raise ValueError("Ids de melhorias repetidos.")
    for m in melhorias:
        if m.get("efeito") not in EFEITOS:
            raise ValueError(f"Melhoria '{m.get('id')}' com efeito desconhecido.")
        precos = m.get("precos") or []
        if not precos or any(not isinstance(p, int) or p <= 0 for p in precos):
            raise ValueError(f"Melhoria '{m.get('id')}' precisa de preços inteiros > 0.")
        if precos != sorted(precos):
            raise ValueError(f"Os preços de '{m.get('id')}' devem crescer a cada nível.")
        if m["efeito"] in PORCENTAGENS and m["valor_por_nivel"] * len(precos) >= 1:
            raise ValueError(f"O efeito de '{m.get('id')}' não pode chegar a 100%.")
        if m["efeito"] == "colher_tudo" and len(precos) != 1:
            raise ValueError("Colher tudo é liberado de uma vez: só pode ter um nível.")


def nivel_maximo(melhoria):
    return len(melhoria["precos"])


def preco(melhoria, nivel):
    """Preço do próximo nível, ou None se já está no máximo."""
    if nivel >= nivel_maximo(melhoria):
        return None
    return melhoria["precos"][nivel]


def custo_da_compra(melhoria, nivel, moedas):
    """Quanto custa subir um nível agora. Recusa se não der para comprar."""
    custo = preco(melhoria, nivel)
    if custo is None:
        raise CompraInvalida("Essa melhoria já está no nível máximo.")
    if moedas < custo:
        raise CompraInvalida(f"Moedas insuficientes: faltam {custo - moedas} 🪙.")
    return custo


def bonus(melhorias, niveis, efeito):
    """Soma do efeito de todas as melhorias compradas."""
    return sum(m["valor_por_nivel"] * niveis.get(m["id"], 0) for m in melhorias if m["efeito"] == efeito)
