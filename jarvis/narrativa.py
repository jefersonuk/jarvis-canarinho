"""Narrativa do JARVIS: roteiro falado, manchete, leituras e cenários.

Dois cérebros: Claude (se ANTHROPIC_API_KEY existir) e regras (sempre disponível, usado como reserva).
Os números vêm sempre do motor quantitativo; o texto só interpreta.
"""
import json
import os
import re
from datetime import datetime

from .util import br, data_extenso, hora_fala, pct_fala, pts_fala

MODELO = "claude-opus-5-5"
TRATAMENTO = "senhor"
NOME = "Jeferson"
ABERTURAS = {  # uma por dia da semana, para a saudação não soar repetida
    0: "Semana nova, mercado novo, e eu já estou com todos os sistemas online!",
    1: "Que excelente dia para operar! Os sistemas estão afiados.",
    2: "Meio de semana e o radar está ligado em tudo o que mexe com o dólar!",
    3: "Que dia promissor! Café na mão e vamos ao mapa do pregão.",
    4: "Sexta-feira, reta final da semana! Vamos fechar com chave de ouro.",
}
MESES_WDO = {"F": "janeiro", "G": "fevereiro", "H": "março", "J": "abril", "K": "maio", "M": "junho",
             "N": "julho", "Q": "agosto", "U": "setembro", "V": "outubro", "X": "novembro", "Z": "dezembro"}


def mes_contrato(cod):
    return MESES_WDO.get((cod or "")[3:4], "vigente")


def _saudacao(h):
    return "Bom dia" if h < 12 else ("Boa tarde" if h < 18 else "Boa noite")


def _dir(v, sobe="sobe", cai="cai", passado=False):
    if passado:
        sobe, cai = "subiu", "caiu"
    return sobe if (v or 0) >= 0 else cai


def _eventos_chave(ctx, n=4):
    dia = ctx.get("pregao") or ctx["data"]
    agora_ = ctx["gerado"][:16]
    futuros = [e for e in ctx["agenda"] if e["quando"][:10] == dia and not e["dia_todo"] and e["quando"][:16] >= agora_]
    imp = {"alta": 0, "média": 1, "baixa": 2}
    pais = {"BR": 0, "US": 0, "EU": 1, "CN": 1}

    def chave(e):
        h = int(e["quando"][11:13])
        return (imp[e["importancia"]], pais.get(e["pais"], 2), 0 if 8 <= h < 18 else 1, e["quando"])
    ev, nomes = [], set()
    for e in sorted((e for e in futuros if e["importancia"] != "baixa"), key=chave):
        if e["evento"] not in nomes:
            ev.append(e)
            nomes.add(e["evento"])
        if len(ev) == n:
            break
    return sorted(ev, key=lambda e: e["quando"])


def _onde(p):
    return {"BR": " no Brasil", "US": " nos Estados Unidos", "EU": " na zona do euro", "CN": " na China",
            "JP": " no Japão"}.get(p, "")


def por_regras(ctx):
    a = ctx["ativos"]
    v = ctx.get("vies") or {}
    w = ctx.get("wdo") or {}
    t = datetime.fromisoformat(ctx["gerado"])
    alvo = datetime.fromisoformat(ctx.get("pregao") or ctx["data"]).date()
    vespera = ctx.get("vespera")
    dxy, em = a.get("dxy", {}), (v.get("fatores") or [{}])[0].get("valor")
    tnx, es, brent = a.get("tnx", {}), a.get("es", {}), a.get("brent", {})
    mes = mes_contrato(w.get("contrato"))
    fech = (ctx.get("fechamento") or {}).get("entrada") or {}
    if vespera:
        frases = ["%s, %s! Missão de hoje cumprida; agora vamos preparar o próximo pregão." % (_saudacao(t.hour), NOME),
                  "São %s, e o próximo pregão é %s, com abertura às 9 horas." % (hora_fala(t), data_extenso(alvo))]
    else:
        frases = ["%s, %s! %s" % (_saudacao(t.hour), NOME, ABERTURAS.get(alvo.weekday(), "Que excelente dia!")),
                  "São %s desta %s, e este é o seu preparo para o pregão de hoje." % (hora_fala(t), data_extenso(alvo))]
    if ctx.get("feriado") and not vespera:
        frases.append("Hoje não há pregão na B3: %s." % ctx["feriado"])
    # fechamento do dia
    if fech.get("fechamento"):
        frases.append("No fechamento de hoje, o mini dólar de %s terminou a %s pontos, %s de %s pontos sobre o ajuste anterior, com máxima de %s e mínima de %s." % (
            mes, pts_fala(fech["fechamento"]), "alta" if fech["mov"] >= 0 else "queda", pts_fala(abs(fech["mov"])),
            pts_fala(fech.get("maxima")), pts_fala(fech.get("minima"))))
        if fech.get("resultado") in ("acerto", "erro"):
            frases.append("O viés da manhã era de %s %s: resultado, %s." % (fech["direcao"], fech["forca"], fech["resultado"]))
    elif vespera and w.get("fechamento_ontem"):
        frases.append("O mini dólar de %s fechou hoje a %s pontos, com máxima de %s e mínima de %s." % (
            mes, pts_fala(w["fechamento_ontem"]), pts_fala(w.get("maxima_ontem")), pts_fala(w.get("minima_ontem"))))
    # exterior
    if vespera:
        if dxy.get("var_dia") is not None:
            frases.append("No dia, o DXY %s %s, a %s pontos, e o Treasury de 10 anos fechou em %s%%, %s de %s pontos-base." % (
                _dir(dxy.get("var_dia"), passado=True), pct_fala(dxy.get("var_dia")), br(dxy.get("ultimo"), 1), br(tnx.get("ultimo"), 2),
                "alta" if (tnx.get("var_dia") or 0) >= 0 else "queda", br(abs(tnx.get("var_dia") or 0), 0)))
        if em is not None:
            frases.append("Desde o fechamento da B3, as moedas emergentes %s em média %s contra o dólar; a noite ainda está no começo." % (
                "perdem" if em > 0 else "ganham", pct_fala(em)))
        if brent.get("var_dia") is not None:
            frases.append("O petróleo Brent %s %s no dia, a %s dólares." % (_dir(brent["var_dia"], passado=True), pct_fala(brent["var_dia"]), br(brent.get("ultimo"), 2)))
    else:
        if dxy.get("ultimo"):
            frases.append("No exterior, o DXY %s %s desde o fechamento da B3, a %s pontos." % (
                _dir(dxy.get("desde_b3")), pct_fala(dxy.get("desde_b3")), br(dxy["ultimo"], 1)))
        if em is not None:
            frases.append("As moedas emergentes, México, África do Sul e Chile, %s em média %s contra o dólar." % (
                "perdem" if em > 0 else "ganham", pct_fala(em)))
        if tnx.get("ultimo"):
            bps = tnx.get("var_dia") or 0
            frases.append("O Treasury de 10 anos está em %s%%, %s de %s pontos-base." % (
                br(tnx["ultimo"], 2), "alta" if bps >= 0 else "queda", br(abs(bps), 0)))
        if es.get("desde_b3") is not None:
            frases.append("O S and P futuro %s %s." % (_dir(es["desde_b3"]), pct_fala(es["desde_b3"])))
    if v:
        quando = "Por enquanto" if vespera else "Somando os fatores"
        if v["direcao"] == "neutro":
            frases.append("%s, o exterior está neutro para o dólar contra o real, com pontuação %s." % (quando, v["score"]))
        else:
            frases.append("%s, o exterior pressiona o dólar para %s, de forma %s: pontuação %s, confiança %s." % (
                quando, "cima" if v["direcao"] == "alta" else "baixo", v["forca"],
                "mais %d" % v["score"] if v["score"] > 0 else "menos %d" % abs(v["score"]), v["confianca"]))
        if v["concordancia"] < 0.5 and v["direcao"] != "neutro":
            frases.append("Os sinais estão trocados lá fora, então o fator local tende a pesar mais.")
    # WDO e referências
    if not vespera and w.get("fechamento_ontem"):
        trecho = "O contrato de %s fechou o último pregão a %s pontos" % (mes, pts_fala(w["fechamento_ontem"]))
        if w.get("ajuste_ontem"):
            trecho += ", com ajuste em %s" % pts_fala(w["ajuste_ontem"])
        frases.append(trecho + ".")
    if vespera and w.get("ajuste_status") == "pendente":
        frases.append("O ajuste de hoje ainda não foi publicado pela B3; até lá, a referência é o fechamento.")
    if w.get("abertura_estimada"):
        frases.append("Pelo exterior, a referência de abertura fica perto de %s pontos%s." % (
            pts_fala(w["abertura_estimada"]), ", e ela será recalculada de madrugada" if vespera else ""))
    if w.get("abertura_offshore") and abs((w.get("offshore_pct") or 0)) >= 0.1:
        frases.append("Já o dólar à vista negociado lá fora %s %s desde as 18 horas, o que aponta abertura perto de %s pontos; quando as duas referências divergem, o real está andando por conta própria." % (
            "sobe" if w["offshore_pct"] > 0 else "cai", pct_fala(w["offshore_pct"]), pts_fala(w["abertura_offshore"])))
    if not vespera and w.get("ajuste_status") == "pendente":
        frases.append("O ajuste do último pregão só aparece na B3 com a abertura; até lá, a referência é o fechamento.")
    amp = ctx.get("amplitude") or {}
    if amp.get("pts"):
        frases.append("A amplitude típica do pregão tem sido de uns %s pontos." % pts_fala(amp["pts"]))
    c = ctx.get("calib") or {}
    if c.get("acerto_gap") is not None and c.get("n_gap") and not vespera:
        frases.append("Na calibração dos últimos %d pregões com sinal, esta leitura acertou a direção da abertura em %d%% das vezes, e a do restante do pregão em %d%%." % (
            c["n_gap"], round(c["acerto_gap"] * 100), round((c.get("acerto_dia") or 0) * 100)))
        if c["n_gap"] < 60:
            frases.append("A amostra ainda é pequena, então trate como pista, não como regra.")
    # agenda do pregão-alvo, com o impacto dos dois principais
    ev = _eventos_chave(ctx)
    if ev:
        partes, vistos = [], set()
        for e in ev:
            if e["evento"] in vistos:
                continue
            vistos.add(e["evento"])
            partes.append("às %s, %s%s" % (hora_fala(datetime.fromisoformat(e["quando"])),
                                           re.sub(r"\s*\(.*?\)", "", e["evento"]), _onde(e["pais"])))
        frases.append(("Na agenda do pregão de amanhã: " if vespera else "Na agenda de hoje: ") + "; ".join(partes) + ".")
        for e in [x for x in ev if x["importancia"] == "alta"][:2]:
            if e.get("impacto"):
                frases.append("Sobre %s: %s" % (re.sub(r"\s*\(.*?\)", "", e["evento"]), e["impacto"]))
    nots = ctx.get("noticias") or []
    if nots:
        frases.append("Nas manchetes:")
        for n in nots[:3]:
            frases.append("Segundo %s: %s." % (n["fonte"], n["titulo"].rstrip(". ")))
    for x in (ctx.get("atencao") or [])[:2]:
        frases.append("Atenção: %s" % x.rstrip(".") + ".")
    if vespera:
        frases.append("Lembrando que isto é contexto, não recomendação. Atualizo tudo às 6 e 40 com a noite lá fora. Bom descanso, %s!" % NOME)
    else:
        frases.append("Lembrando que isto é contexto, não recomendação. Bom pregão, %s! Se quiser destrinchar "
                      "qualquer ponto, estou no console." % NOME)

    # manchete, leituras e cenários
    rot = "Véspera de %s" % alvo.strftime("%d/%m") if vespera else None
    if v and v["direcao"] != "neutro":
        manchete = "Exterior empurra o dólar para %s (%+d) — confiança %s" % (
            "cima" if v["direcao"] == "alta" else "baixo", v["score"], v["confianca"])
    else:
        manchete = "Exterior neutro para o dólar — o pregão depende da agenda e do fator local"
    if rot:
        manchete = rot + ": " + manchete[0].lower() + manchete[1:]
    lg = "DXY %s %s %s, emergentes %s %s e Treasury 10a a %s%%." % (
        _dir(dxy.get("var_dia" if vespera else "desde_b3")), pct_fala(dxy.get("var_dia" if vespera else "desde_b3")),
        "no dia" if vespera else "desde a B3", "perdem" if (em or 0) > 0 else "ganham", pct_fala(em), br(tnx.get("ultimo"), 2))
    di = (ctx.get("local") or {}).get("di") or {}
    ll = "Juros futuros (%s) em %s%%; " % (di.get("contrato", "DI"), br(di.get("ultimo") or di.get("ajuste_anterior"), 3)) if di else ""
    if nots:
        temas = sorted({t_ for n in nots[:5] for t_ in n.get("tags", []) if t_ in ("Fiscal", "BC/Juros", "Política")})
        ll += "temas locais em destaque: %s." % (", ".join(temas) or "câmbio")
    cen = []
    if w.get("abertura_estimada"):
        cen.append({"nome": "Base", "gatilho": "Exterior se mantém",
                    "descricao": "Abertura perto de %s e oscilação de ~%s pontos em torno da referência." % (
                        pts_fala(w["abertura_estimada"]), pts_fala(amp.get("pts")))})
    if ev:
        e = ev[0]
        cen.append({"nome": "Agenda", "gatilho": "%s às %s" % (e["evento"], datetime.fromisoformat(e["quando"]).strftime("%H:%M")),
                    "descricao": e.get("impacto") or "Surpresa no número muda o rumo do dia."})
    cen.append({"nome": "Local", "gatilho": "Fiscal / Banco Central",
                "descricao": "Ruído fiscal ou fala do BC pode descolar o real do exterior, como indica a correlação recente."})
    return {"manchete": manchete, "roteiro": frases, "leitura_global": lg, "leitura_local": ll,
            "cenarios": cen, "noticias": [], "atencao": ctx.get("atencao") or []}


# ------------------------------------------------------------------ Claude
ESQUEMA = {
    "type": "object",
    "properties": {
        "manchete": {"type": "string"},
        "roteiro": {"type": "array", "items": {"type": "string"}},
        "leitura_global": {"type": "string"},
        "leitura_local": {"type": "string"},
        "cenarios": {"type": "array", "items": {
            "type": "object",
            "properties": {"nome": {"type": "string"}, "gatilho": {"type": "string"},
                           "descricao": {"type": "string"}},
            "required": ["nome", "gatilho", "descricao"], "additionalProperties": False}},
        "noticias": {"type": "array", "items": {
            "type": "object",
            "properties": {"indice": {"type": "integer"}, "resumo": {"type": "string"},
                           "efeito": {"type": "string", "enum": ["alta", "baixa", "neutro", "incerto"]}},
            "required": ["indice", "resumo", "efeito"], "additionalProperties": False}},
        "atencao": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["manchete", "roteiro", "leitura_global", "leitura_local", "cenarios", "noticias", "atencao"],
    "additionalProperties": False,
}

SISTEMA = """Você é o J.A.R.V.I.S. Canarinho, assistente pessoal do Jeferson, trader brasileiro de mini dólar (WDOFUT, B3).
Todas as manhãs você prepara o briefing antes do pregão, em português do Brasil, com o tom de um mordomo-analista:
preciso, animado sem exagero, levemente espirituoso, nunca prolixo. Chame-o de Jeferson na abertura e no fecho; no meio, "senhor".

Regras inegociáveis:
- Use SOMENTE os números do JSON fornecido. Não invente cotações, consensos, datas ou fatos. Se algo faltar, não mencione.
- Não dê recomendação de compra ou venda, preço-alvo ou garantia. Fale de viés, cenários, níveis de referência e riscos.
- O viés (score de -100 a +100) é calculado pelo motor quantitativo: interprete-o, não o altere. Positivo = pressão de alta no dólar contra o real.
- Seja honesto sobre a calibração: se o acerto histórico for perto de 50%, diga que o sinal é fraco.
- Notícias: resuma com suas palavras (no máximo 2 frases cada), sem copiar trechos, e diga o efeito provável no dólar contra o real.
- Escolha até 6 notícias realmente relevantes para o câmbio, pelo índice da lista.

O "roteiro" será lido por voz sintética. Escreva 18 a 30 frases curtas (230 a 380 palavras no total), uma por item:
- comece com a saudação do horário e o nome, com energia ("Bom dia, Jeferson! Que excelente dia para operar..."), variando a frase de abertura; termine lembrando que é contexto, não recomendação, desejando bom pregão e dizendo que está no console para conversar;
- ordem: exterior (DXY, emergentes, Treasuries, bolsas, commodities) → viés e confiança → WDO (fechamento, ajuste, referência de abertura, amplitude) → agenda do dia com horários → duas ou três notícias → o que mudaria o cenário;
- números no formato brasileiro (5.604 pontos; 0,32%); horários por extenso ("às 10 e 30", "às 12 horas");
- escreva "pontos-base" em vez de bps, "S and P" em vez de S&P, sem siglas obscuras, sem emojis, sem markdown.
Pregão-alvo: o JSON traz "pregao_alvo" e "vespera". Se vespera = true, o pregão de hoje já fechou: comece pelo fechamento de hoje (campo "fechamento_do_dia", se houver), fale do exterior no dia e desde as 18h, e prepare o pregão-alvo (agenda dele, referência de abertura, o que observar de madrugada); diga que a leitura será atualizada às 6 e 40. Use o campo "impacto" de cada evento da agenda para explicar como ele pode mexer no WDO.
A "manchete" tem no máximo 110 caracteres. "leitura_global" e "leitura_local" têm 2 a 3 frases cada.
"cenarios": 2 ou 3 (ex.: base, alternativo, risco), cada um com gatilho objetivo. "atencao": até 4 alertas curtos."""


def _compacto(ctx):
    a = {k: {kk: v.get(kk) for kk in ("nome", "ultimo", "var_dia", "desde_b3", "var_5d", "acima_mm20")}
         for k, v in ctx["ativos"].items()}
    nots = [{"indice": i, "titulo": n["titulo"], "fonte": n["fonte"], "quando": n["quando"][11:16],
             "trecho_do_feed": n.get("resumo_feed", "")[:200], "tags": n.get("tags")}
            for i, n in enumerate(ctx.get("noticias") or [])]
    calib = {k: v for k, v in (ctx.get("calib") or {}).items() if k not in ("serie", "desvios")}
    return {
        "agora": ctx["gerado"], "data": ctx["data"], "feriado_b3": ctx.get("feriado"),
        "pregao_alvo": ctx.get("pregao"), "vespera": ctx.get("vespera"),
        "fechamento_do_dia": (ctx.get("fechamento") or {}).get("entrada"),
        "ativos_exterior": a, "vies_do_motor": ctx.get("vies"), "calibracao_60d": calib,
        "regime_usdbrl": ctx.get("regime"), "wdo": ctx.get("wdo"), "amplitude": ctx.get("amplitude"),
        "niveis": ctx.get("niveis"), "local": ctx.get("local"),
        "agenda": [{k: e.get(k) for k in ("quando", "pais", "evento", "importancia", "consenso", "anterior", "atual", "impacto")}
                   for e in ctx.get("agenda") or [] if e["importancia"] != "baixa"],
        "noticias": nots, "alertas_do_motor": ctx.get("atencao"),
    }


def por_claude(ctx, erros):
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic
    except ImportError:
        erros.append("Claude: pacote anthropic não instalado")
        return None
    client = anthropic.Anthropic()
    pedido = dict(
        model=MODELO,
        max_tokens=16000,
        system=SISTEMA,
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": ESQUEMA}},
        messages=[{"role": "user", "content": "Dados do motor (JSON):\n" + json.dumps(
            _compacto(ctx), ensure_ascii=False, default=str) + "\n\nPrepare o briefing de hoje."}],
    )
    try:
        try:
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **pedido)
        except (anthropic.BadRequestError, TypeError):
            resp = client.messages.create(**pedido)
        if resp.stop_reason == "refusal":
            erros.append("Claude recusou o pedido; usando o cérebro de regras")
            return None
        texto = next(b.text for b in resp.content if b.type == "text")
        out = json.loads(texto)
    except anthropic.AuthenticationError:
        erros.append("Claude: chave inválida")
        return None
    except anthropic.RateLimitError:
        erros.append("Claude: limite de requisições")
        return None
    except anthropic.APIStatusError as e:
        erros.append("Claude: erro %s" % e.status_code)
        return None
    except anthropic.APIConnectionError:
        erros.append("Claude: sem conexão")
        return None
    except (StopIteration, ValueError) as e:
        erros.append("Claude: resposta inválida (%s)" % e)
        return None
    nots = ctx.get("noticias") or []
    for n in out.get("noticias", []):
        i = n.get("indice")
        if isinstance(i, int) and 0 <= i < len(nots):
            nots[i]["resumo"] = n["resumo"]
            nots[i]["efeito"] = n["efeito"]
            nots[i]["destaque"] = True
    out["_uso"] = {"entrada": resp.usage.input_tokens, "saida": resp.usage.output_tokens}
    return out


def gera(ctx, erros):
    out = por_claude(ctx, erros)
    if out and len(out.get("roteiro") or []) >= 8:
        out["cerebro"] = "Claude Opus 5.5"
        return out
    out = por_regras(ctx)
    out["cerebro"] = "regras"
    return out
