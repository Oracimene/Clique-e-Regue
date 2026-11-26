"""Regras dos eventos educativos.

A cada N cliques que fazem a planta crescer, acontece um evento na várzea
(chuva, maré, visita do peconheiro...) com uma pergunta sobre o açaí.
Acertar dá moedas e às vezes repõe água, luz ou nutrientes. Errar não tira
nada: o jogador vê a explicação do mesmo jeito.

Funções puras (sem Flask nem banco) para ficarem fáceis de testar.
"""


class RespostaInvalida(ValueError):
    """Resposta que não pode ser aceita."""


def validar_config(config, necessidades_ids):
    if not isinstance(config.get("cliques_entre_eventos"), int) or config["cliques_entre_eventos"] <= 0:
        raise ValueError("cliques_entre_eventos precisa ser inteiro > 0.")
    eventos = config.get("eventos") or []
    if not eventos:
        raise ValueError("Precisa de pelo menos um evento.")
    ids = set()
    for e in eventos:
        if e.get("id") in ids:
            raise ValueError(f"Evento repetido: {e.get('id')}.")
        ids.add(e.get("id"))
        for campo in ("titulo", "texto", "pergunta", "explicacao"):
            if not e.get(campo):
                raise ValueError(f"Evento '{e.get('id')}' sem {campo}.")
        opcoes = e.get("opcoes") or []
        if len(opcoes) < 2 or len(set(opcoes)) != len(opcoes):
            raise ValueError(f"Evento '{e.get('id')}' precisa de 2 ou mais opções diferentes.")
        if not isinstance(e.get("correta"), int) or not 0 <= e["correta"] < len(opcoes):
            raise ValueError(f"Evento '{e.get('id')}' com resposta correta fora das opções.")
        if e.get("recompensa_moedas", -1) < 0:
            raise ValueError(f"Evento '{e.get('id')}' com recompensa negativa.")
        for alvo, valor in (e.get("efeito") or {}).items():
            if alvo not in necessidades_ids or valor <= 0:
                raise ValueError(f"Evento '{e.get('id')}' com efeito inválido.")


def deve_disparar(cliques_desde_ultimo, cliques_entre_eventos, evento_pendente):
    """Um evento novo só aparece se não houver outro esperando resposta."""
    return evento_pendente is None and cliques_desde_ultimo >= cliques_entre_eventos


def proximo_evento(eventos, vistos):
    """Os eventos aparecem em ordem e recomeçam depois do último,
    assim o jogador passa por todos os conteúdos."""
    return eventos[vistos % len(eventos)]


def publico(evento):
    """O que o navegador pode ver antes da resposta (sem a alternativa correta)."""
    return {
        "id": evento["id"],
        "titulo": evento["titulo"],
        "icone": evento["icone"],
        "texto": evento["texto"],
        "pergunta": evento["pergunta"],
        "opcoes": evento["opcoes"],
    }


def corrigir(evento, resposta):
    """Devolve True se acertou. Resposta precisa ser o índice de uma opção."""
    if isinstance(resposta, bool) or not isinstance(resposta, int) or not 0 <= resposta < len(evento["opcoes"]):
        raise RespostaInvalida("Resposta inválida.")
    return resposta == evento["correta"]
