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


def _dir(v, sobe="sobe", cai="cai"):
    return sobe if (v or 0) >= 0 else cai


def _eventos_chave(ctx, n=4):
    hoje = ctx["data"]
    agora_ = ctx["gerado"][:16]
    futuros = [e for e in ctx["agenda"] if e["quando"][:10] == hoje and not e["dia_todo"] and e["quando"][:16] >= agora_]
    ev = [e for e in futuros if e["importancia"] == "alta"]
    if len(ev) < n:
        ev += [e for e in futuros if e["importancia"] == "média" and e not in ev][: n - len(ev)]
    return sorted(ev, key=lambda e: e["quando"])[:n]


# ------------------------------------------------------------------ regras
def por_regras(ctx):
    a = ctx["ativos"]
    v = ctx.get("vies") or {}
    w = ctx.get("wdo") or {}
    t = datetime.fromisoformat(ctx["gerado"])
    dxy, em = a.get("dxy", {}), (v.get("fatores") or [{}])[0].get("valor")
    tnx, es = a.get("tnx", {}), a.get("es", {})
    mes = mes_contrato(w.get("contrato"))
    frases = ["%s, %s! %s" % (_saudacao(t.hour), NOME, ABERTURAS.get(t.weekday(), "Que excelente dia!")),
              "São %s desta %s, e este é o seu preparo para o mini dólar." % (hora_fala(t), data_extenso(t.date()))]
    if ctx.get("feriado"):
        frases.append("Hoje não há pregão na B3: %s. Sigo acompanhando o exterior." % ctx["feriado"])
    # exterior
    if dxy.get("ultimo"):
        frases.append("No exterior, o DXY %s %s desde o fechamento da B3, a %s pontos." % (
            _dir(dxy.get("desde_b3")), pct_fala(dxy.get("desde_b3")), br(dxy["ultimo"], 1)))
    if em is not None:
        frases.append("As moedas emergentes, México, África do Sul e Chile, %s em média %s contra o dólar." % (
            "perdem" if em > 0 else "ganham", pct_fala(em)))
    if tnx.get("ultimo"):
        bps = tnx.get("var_dia") or 0
        frases.append("O Treasury de 10 anos está em %s%%, %s de %s pontos-base no dia." % (
            br(tnx["ultimo"], 2), "alta" if bps >= 0 else "queda", br(abs(bps), 0)))
    if es.get("desde_b3") is not None:
        frases.append("O S and P futuro %s %s." % (_dir(es["desde_b3"]), pct_fala(es["desde_b3"])))
    # viés
    if v:
        if v["direcao"] == "neutro":
            frases.append("Somando os fatores, o exterior está neutro para o dólar contra o real, com pontuação %s." % v["score"])
        else:
            frases.append("Somando os fatores, o exterior pressiona o dólar para %s, de forma %s: pontuação %s, confiança %s." % (
                "cima" if v["direcao"] == "alta" else "baixo", v["forca"], "mais %d" % v["score"] if v["score"] > 0
                else "menos %d" % abs(v["score"]), v["confianca"]))
        if v["concordancia"] < 0.5 and v["direcao"] != "neutro":
            frases.append("Os sinais estão trocados lá fora, então o fator local tende a pesar mais.")
    # WDO
    if w.get("fechamento_ontem"):
        trecho = "O contrato de %s fechou o último pregão a %s pontos" % (mes, pts_fala(w["fechamento_ontem"]))
        if w.get("ajuste_ontem"):
            trecho += ", com ajuste em %s" % pts_fala(w["ajuste_ontem"])
        frases.append(trecho + ".")
    if w.get("abertura_estimada"):
        frases.append("Pelo exterior, a referência de abertura fica perto de %s pontos." % pts_fala(w["abertura_estimada"]))
    amp = ctx.get("amplitude") or {}
    if amp.get("pts"):
        frases.append("A amplitude típica do dia tem sido de uns %s pontos." % pts_fala(amp["pts"]))
    c = ctx.get("calib") or {}
    if c.get("acerto_gap") is not None and c.get("n_gap"):
        frases.append("Na calibração dos últimos %d pregões com sinal, esta leitura acertou a direção da abertura em %d%% das vezes, e a do restante do pregão em %d%%." % (
            c["n_gap"], round(c["acerto_gap"] * 100), round((c.get("acerto_dia") or 0) * 100)))
        if c["n_gap"] < 60:
            frases.append("A amostra ainda é pequena, então trate como pista, não como regra.")
    # agenda
    ev = _eventos_chave(ctx)
    if ev:
        partes, vistos = [], set()
        for e in ev:
            if e["evento"] in vistos:
                continue
            vistos.add(e["evento"])
            q = datetime.fromisoformat(e["quando"])
            onde = {"BR": " no Brasil", "US": " nos Estados Unidos", "EU": " na zona do euro",
                    "CN": " na China", "JP": " no Japão"}.get(e["pais"], "")
            partes.append("às %s, %s%s" % (hora_fala(q), re.sub(r"\s*\(.*?\)", "", e["evento"]), onde))
        frases.append("Na agenda de hoje: " + "; ".join(partes) + ".")
    # notícias
    nots = ctx.get("noticias") or []
    if nots:
        frases.append("Nas manchetes:")
        for n in nots[:3]:
            frases.append("Segundo %s: %s." % (n["fonte"], n["titulo"].rstrip(". ")))
    for x in (ctx.get("atencao") or [])[:2]:
        frases.append("Atenção: %s" % x.rstrip(".") + ".")
    frases.append("Lembrando que isto é contexto, não recomendação. Bom pregão, %s! Se quiser destrinchar "
                  "qualquer ponto, estou no console." % NOME)

    # manchete e leituras
    if v and v["direcao"] != "neutro":
        manchete = "Exterior empurra o dólar para %s (%+d) — confiança %s" % (
            "cima" if v["direcao"] == "alta" else "baixo", v["score"], v["confianca"])
    else:
        manchete = "Exterior neutro para o dólar — o dia depende da agenda e do fator local"
    lg = "DXY %s %s, emergentes %s %s e Treasury 10a a %s%%." % (
        _dir(dxy.get("desde_b3")), pct_fala(dxy.get("desde_b3")), "perdem" if (em or 0) > 0 else "ganham",
        pct_fala(em), br(tnx.get("ultimo"), 2))
    di = (ctx.get("local") or {}).get("di") or {}
    ll = "Juros futuros (%s) em %s%%; " % (di.get("contrato", "DI"), br(di.get("ultimo") or di.get("ajuste_anterior"), 3)) if di else ""
    if nots:
        temas = sorted({t for n in nots[:5] for t in n.get("tags", []) if t in ("Fiscal", "BC/Juros", "Política")})
        ll += "temas locais em destaque: %s." % (", ".join(temas) or "câmbio")
    cen = []
    if w.get("abertura_estimada"):
        cen.append({"nome": "Base", "gatilho": "Exterior se mantém",
                    "descricao": "Abertura perto de %s e oscilação de ~%s pontos em torno do ajuste." % (
                        pts_fala(w["abertura_estimada"]), pts_fala(amp.get("pts")))})
    if ev:
        e = ev[0]
        cen.append({"nome": "Agenda", "gatilho": "%s às %s" % (e["evento"], datetime.fromisoformat(e["quando"]).strftime("%H:%M")),
                    "descricao": "Número acima do consenso tende a %s o dólar lá fora; abaixo, o contrário." % (
                        "fortalecer" if e.get("efeito_surpresa", 0) >= 0 else "enfraquecer")})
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
        "ativos_exterior": a, "vies_do_motor": ctx.get("vies"), "calibracao_60d": calib,
        "regime_usdbrl": ctx.get("regime"), "wdo": ctx.get("wdo"), "amplitude": ctx.get("amplitude"),
        "niveis": ctx.get("niveis"), "local": ctx.get("local"),
        "agenda": [{k: e.get(k) for k in ("quando", "pais", "evento", "importancia", "consenso", "anterior", "atual")}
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


# ------------------------------------------------------------------ fechamento
def roteiro_fechamento(ctx, fech):
    w = ctx.get("wdo") or {}
    frases = ["Boa noite, %s! Fechamento do pregão desta %s." % (NOME, data_extenso(datetime.fromisoformat(ctx["gerado"]).date()))]
    if fech.get("fechamento"):
        frases.append("O mini dólar de %s terminou a %s pontos, %s de %s pontos sobre o ajuste anterior." % (
            mes_contrato(w.get("contrato")), pts_fala(fech["fechamento"]),
            "alta" if fech["mov"] >= 0 else "queda", pts_fala(abs(fech["mov"]))))
        if w.get("maxima") and w.get("minima"):
            frases.append("A máxima foi %s e a mínima %s: amplitude de %s pontos." % (
                pts_fala(w["maxima"]), pts_fala(w["minima"]), pts_fala(w["maxima"] - w["minima"])))
    if fech.get("resultado") in ("acerto", "erro"):
        frases.append("O viés da manhã era de %s %s, e o resultado foi um %s." % (
            fech["direcao"], fech["forca"], fech["resultado"]))
    elif fech.get("resultado") == "neutro":
        frases.append("O viés da manhã era neutro, então o dia não entra no placar.")
    pl = ctx.get("placar") or {}
    if pl.get("n"):
        frases.append("No placar, são %d acertos em %d dias com sinal." % (pl["acertos"], pl["n"]))
    amanha = [e for e in ctx.get("agenda") or [] if e["quando"][:10] > ctx["data"] and e["importancia"] == "alta"][:3]
    if amanha:
        frases.append("Para o próximo pregão, atenção a: " + "; ".join(
            "%s às %s" % (e["evento"], hora_fala(datetime.fromisoformat(e["quando"]))) for e in amanha) + ".")
    frases.append("O briefing completo sai antes da abertura. Bom descanso, %s!" % NOME)
    return frases
