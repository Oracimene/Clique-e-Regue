"""Regras das necessidades básicas da planta e das ações de cuidado.

Cada necessidade (água, luz, nutrientes) vai de 0 a 100. Ela cai com o tempo
e a cada clique, porque a planta usa o que tem para crescer. As ações de
cuidado repõem uma necessidade e depois precisam de um tempo de recarga.

Funções puras (sem Flask nem banco) para ficarem fáceis de testar.
"""

import math

MAXIMO = 100
BEM_CUIDADA = 70  # todas as necessidades a partir disso: clique vale +1
BAIXO = 30  # abaixo disso a interface avisa que está acabando
EXCESSO = 95  # a partir disso o cuidado é recusado (excesso faz mal)


class PlantaPrecisaDeCuidado(ValueError):
    """Alguma necessidade zerou e a planta não consegue crescer."""


class CuidadoInvalido(ValueError):
    """Cuidado que não pode ser feito agora."""


def validar_config(necessidades, cuidados):
    """Garante que as necessidades e os cuidados do JSON estão bem formados."""
    ids = {n.get("id") for n in necessidades}
    if not necessidades or len(ids) != len(necessidades):
        raise ValueError("A planta precisa de necessidades com ids únicos.")
    for n in necessidades:
        if n.get("perda_por_minuto", -1) < 0 or n.get("consumo_por_clique", -1) < 0:
            raise ValueError(f"Necessidade '{n.get('id')}' com perda ou consumo negativo.")
    cobertas = set()
    for c in cuidados:
        if c.get("necessidade") not in ids:
            raise ValueError(f"Cuidado '{c.get('id')}' aponta para necessidade inexistente.")
        if c.get("recupera", 0) <= 0 or c.get("recarga_segundos", -1) < 0:
            raise ValueError(f"Cuidado '{c.get('id')}' precisa recuperar algo e ter recarga >= 0.")
        cobertas.add(c["necessidade"])
    if cobertas != ids:
        raise ValueError("Toda necessidade precisa de pelo menos um cuidado que a reponha.")


def _limitar(valor):
    return max(0.0, min(float(MAXIMO), valor))


def cheias(necessidades):
    return {n["id"]: float(MAXIMO) for n in necessidades}


def normalizar(valores, necessidades):
    """Uma chave por necessidade, sempre entre 0 e 100 (protege contra dados ruins)."""
    if not isinstance(valores, dict):
        valores = {}
    resultado = {}
    for n in necessidades:
        try:
            resultado[n["id"]] = _limitar(float(valores.get(n["id"], MAXIMO)))
        except (TypeError, ValueError):
            resultado[n["id"]] = float(MAXIMO)
    return resultado


def perda_por_minuto(necessidade, economia=None):
    return necessidade["perda_por_minuto"] * (1 - (economia or {}).get(necessidade["id"], 0))


def decair(valores, atualizado_em, agora, necessidades, economia=None):
    """Quanto sobrou de cada necessidade depois do tempo que passou."""
    valores = normalizar(valores, necessidades)
    minutos = max(0.0, (agora - atualizado_em).total_seconds() / 60)
    return {
        n["id"]: _limitar(valores[n["id"]] - perda_por_minuto(n, economia) * minutos)
        for n in necessidades
    }


def bem_cuidada(valores):
    return all(v >= BEM_CUIDADA for v in valores.values())


def zerada(valores, necessidades):
    """A primeira necessidade que acabou, ou None."""
    for n in necessidades:
        if valores[n["id"]] <= 0:
            return n
    return None


def crescer(valores, necessidades, economia=None):
    """Consome o que a planta usa num clique e devolve (novos_valores, bonus).

    - Se alguma necessidade está zerada -> PlantaPrecisaDeCuidado (nada muda).
    - Se todas estão em BEM_CUIDADA ou mais, o clique ganha +1 de bônus.
    """
    valores = normalizar(valores, necessidades)
    falta = zerada(valores, necessidades)
    if falta:
        raise PlantaPrecisaDeCuidado(falta["alerta"])
    bonus = 1 if bem_cuidada(valores) else 0
    economia = economia or {}
    novos = {
        n["id"]: _limitar(valores[n["id"]] - n["consumo_por_clique"] * (1 - economia.get(n["id"], 0)))
        for n in necessidades
    }
    return novos, bonus


def repor(valores, efeito, necessidades):
    """Soma o efeito de um evento (ex.: {"agua": 30}) sem passar de 100."""
    valores = normalizar(valores, necessidades)
    return {k: _limitar(v + (efeito or {}).get(k, 0)) for k, v in valores.items()}


def recarga_restante(ultimo_uso, agora, segundos):
    """Segundos inteiros que faltam para o cuidado poder ser usado de novo."""
    if ultimo_uso is None:
        return 0
    decorrido = (agora - ultimo_uso).total_seconds()
    return max(0, math.ceil(segundos - decorrido))


def cuidar(valores, cuidado_id, cuidados, necessidades, ultimo_uso, agora):
    """Aplica um cuidado e devolve os novos valores.

    - Cuidado desconhecido, ainda em recarga ou necessidade já cheia
      (acima de EXCESSO) -> CuidadoInvalido (nada muda).
    """
    cuidado = next((c for c in cuidados if c["id"] == cuidado_id), None) if isinstance(cuidado_id, str) else None
    if cuidado is None:
        raise CuidadoInvalido("Cuidado inválido.")

    restante = recarga_restante(ultimo_uso, agora, cuidado["recarga_segundos"])
    if restante > 0:
        raise CuidadoInvalido(f"Espere {restante}s para usar '{cuidado['nome']}' de novo.")

    valores = normalizar(valores, necessidades)
    alvo = cuidado["necessidade"]
    if valores[alvo] >= EXCESSO:
        raise CuidadoInvalido(cuidado["excesso"])

    novos = dict(valores)
    novos[alvo] = _limitar(valores[alvo] + cuidado["recupera"])
    return novos
