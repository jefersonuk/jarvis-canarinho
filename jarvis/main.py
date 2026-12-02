"""Orquestra o JARVIS: briefing (manhã), atualizar (durante o pregão) e fechamento (noite).

Uso: python -m jarvis [--modo auto|briefing|atualizar|fechamento]
"""
import argparse
import os
import statistics
from datetime import datetime, timedelta

from . import agenda, mercado, narrativa, noticias, voz
from .util import (BRT, DADOS, agora, data_extenso, dia_util, feriado, jload, jsave, pregao_alvo,
                   ultimo_util_mes, util_anterior, util_seguinte)

BRIEFING = os.path.join(DADOS, "briefing.json")
HIST = os.path.join(DADOS, "historico.json")


def modo_auto(t):
    m = t.hour * 60 + t.minute
    return "briefing" if m < 9 * 60 else ("atualizar" if m < 18 * 60 + 30 else "fechamento")


def ultimo_pregao_ate(d):
    while not dia_util(d):
        d -= timedelta(days=1)
    return d


# ------------------------------------------------------------------ WDO e histórico
def processa_wdo(wdo, hist):
    """Guarda a sessão no histórico e devolve fechamento/ajuste do pregão anterior.

    Como a B3 se comporta (visto em 01-02/12/2026): os limites de oscilação são centrados no ajuste do
    pregão anterior ao pregão a que se referem, e o campo "ajuste anterior" muda À TARDE, durante o
    próprio pregão, para o ajuste do dia assim que ele é calculado (~16h). Então:
    campo ≈ centro dos limites → é o ajuste do pregão anterior; campo ≠ centro → é o ajuste do pregão
    dos limites, e o ajuste anterior é o centro.
    """
    h = hist.setdefault("wdo", {})
    c = datetime.strptime(wdo["carimbo"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=BRT)
    em_sessao = dia_util(c.date()) and 9 <= c.hour < 18
    fechada = dia_util(c.date()) and c.hour >= 18
    if em_sessao or fechada:
        sessao = c.date()
    else:
        sessao = util_anterior(c.date()) if dia_util(c.date()) else ultimo_pregao_ate(c.date())
    s_iso = sessao.isoformat()
    reg = h.setdefault(s_iso, {})
    if wdo.get("ultimo"):
        reg.update({k: wdo.get(k) for k in ("contrato", "abertura", "maxima", "minima", "ultimo", "medio", "volume")})
        reg["capturado"] = wdo["carimbo"]
    aj, la, lb = wdo.get("ajuste_anterior"), wdo.get("limite_alto"), wdo.get("limite_baixo")
    centro = (la + lb) / 2 if (la and lb) else None
    # a que pregão os limites se referem
    if em_sessao or (dia_util(c.date()) and c.hour < 9):
        s_lim = c.date()
    elif fechada:
        rolou = centro is not None and reg.get("centro_lim") and abs(centro - reg["centro_lim"]) > 1
        s_lim = util_seguinte(c.date()) if rolou else c.date()
    else:
        s_lim = util_seguinte(c.date())
    if em_sessao and centro is not None:
        reg.setdefault("centro_lim", centro)
    if aj and centro is not None:
        if abs(aj - centro) <= 3:     # campo = ajuste do pregão anterior ao dos limites
            alvo_aj = util_anterior(s_lim)
        else:                         # campo = ajuste do próprio pregão dos limites (já calculado)
            alvo_aj = s_lim
            ant = h.setdefault(util_anterior(s_lim).isoformat(), {})
            if ant.get("ajuste_status") != "oficial":
                ant["ajuste"], ant["ajuste_status"] = round(centro, 3), "aprox. (centro dos limites)"
        r_aj = h.setdefault(alvo_aj.isoformat(), {})
        r_aj["ajuste"], r_aj["ajuste_status"] = aj, "oficial"
    for k in sorted(h)[:-400]:
        del h[k]
    ontem = util_anterior(sessao).isoformat() if em_sessao else s_iso
    r = h.get(ontem) or {}
    hoje_reg = h.get(s_iso) or {}
    out = dict(wdo)
    out.update({"sessao": s_iso if em_sessao else None, "sessao_anterior": ontem,
                "fechamento_ontem": r.get("ultimo"), "ajuste_ontem": r.get("ajuste"),
                "ajuste_status": r.get("ajuste_status") or "pendente", "maxima_ontem": r.get("maxima"),
                "minima_ontem": r.get("minima"), "abertura_ontem": r.get("abertura"),
                "em_sessao": em_sessao, "em_curso": em_sessao, "pre_abertura": not em_sessao, "fechado_hoje": fechada,
                # referência do dia em curso (ou do que fechou): o ajuste do pregão anterior a ele
                "ajuste_ref_sessao": (h.get(util_anterior(sessao).isoformat()) or {}).get("ajuste"),
                "ajuste_do_dia": hoje_reg.get("ajuste") if (em_sessao or fechada) else None})
    if not out["ajuste_ontem"]:
        out["ajuste_status"] = "pendente"
    out["ajuste_usado_hoje"] = out["ajuste_ref_sessao"] if fechada else None
    return out


def amplitude(hist, amp_brl, preco):
    sess = [v for k, v in sorted((hist.get("wdo") or {}).items()) if v.get("maxima") and v.get("minima")][-15:]
    if len(sess) >= 10:
        amps = [v["maxima"] - v["minima"] for v in sess]
        return {"pts": statistics.mean(amps), "mediana_pts": statistics.median(amps), "n": len(amps), "fonte": "WDO"}
    if amp_brl and preco:
        return {"pts": preco * amp_brl["media_pct"] / 100, "mediana_pts": preco * amp_brl["mediana_pct"] / 100,
                "n": amp_brl["n"], "fonte": "USD/BRL 9h-18h"}
    return None


def niveis(w, amp, ptax):
    if w.get("ajuste_ontem"):
        base, rotulo = w["ajuste_ontem"], "Ajuste"
    elif w.get("ajuste_status") == "pendente" and w.get("fechamento_ontem"):
        base, rotulo = w["fechamento_ontem"], "Fechamento (ajuste pendente)"
    else:
        base, rotulo = w.get("ajuste_anterior") or w.get("fechamento_ontem"), "Ajuste"
    if not base:
        return []
    lv = [(rotulo, base, "ajuste")]
    ref = w.get("ajuste_usado_hoje") or (w.get("ajuste_anterior") if w.get("ajuste_status") == "pendente" else None)
    if ref:
        lv.append(("Ajuste anterior ao último pregão", ref, "ext"))
    if w.get("abertura_offshore"):
        lv.append(("Abertura pelo offshore", w["abertura_offshore"], "est"))
    if amp and amp.get("pts"):
        a = amp["pts"]
        lv += [("+1 amplitude", base + a, "amp"), ("+½ amplitude", base + a / 2, "amp"),
               ("−½ amplitude", base - a / 2, "amp"), ("−1 amplitude", base - a, "amp")]
    pend = w.get("fechado_hoje") or w.get("ajuste_status") == "pendente"
    for nome, k, tipo in (("Fechamento anterior", "fechamento_ontem" if not pend else "_nada", "fech"), ("Máxima anterior", "maxima_ontem", "ext"),
                          ("Mínima anterior", "minima_ontem", "ext"), ("Abertura estimada", "abertura_estimada", "est"),
                          ("Limite de alta", "limite_alto", "lim"), ("Limite de baixa", "limite_baixo", "lim")):
        if w.get(k):
            lv.append((nome, w[k], tipo))
    if ptax and ptax.get("venda"):
        lv.append(("PTAX ×1000 · %s/%s" % (ptax["data"][8:10], ptax["data"][5:7]), ptax["venda"] * 1000, "ptax"))
    return [{"nome": n, "preco": round(p, 1), "tipo": tp} for n, p, tp in sorted(lv, key=lambda x: -x[1])]


def alertas(hoje, ctx):
    al = []
    if dia_util(hoje):
        if hoje == ultimo_util_mes(hoje):
            al.append("Último dia útil do mês: PTAX de fim de mês define a liquidação do WDO vigente")
        elif 0 <= (ultimo_util_mes(hoje) - hoje).days <= 6:
            al.append("Semana de rolagem: a liquidez migra para o próximo vencimento")
        primeiro = hoje.replace(day=1)
        while not dia_util(primeiro):
            primeiro += timedelta(days=1)
        if hoje == primeiro:
            al.append("Primeiro dia útil do mês: vencimento do contrato anterior; confira o contrato vigente")
    altos = [e for e in ctx["agenda"] if e["quando"][:10] == hoje.isoformat() and e["importancia"] == "alta"]
    if len(altos) >= 3:
        al.append("Agenda carregada: %d eventos de alta importância hoje" % len(altos))
    feri = [e for e in ctx["agenda"] if "Feriado" in e["evento"] and e["quando"][:10] == hoje.isoformat()]
    for e in feri:
        al.append("%s %s: liquidez menor lá fora" % (e["bandeira"], e["evento"]))
    rg = ctx.get("regime") or {}
    if rg.get("vol_percentil", 0) >= 80:
        al.append("Volatilidade do real no percentil %d do ano: ajuste o tamanho" % rg["vol_percentil"])
    v = ctx.get("vies") or {}
    if v and v.get("direcao") != "neutro" and v.get("concordancia", 1) < 0.5:
        al.append("Fatores do exterior divergem entre si: sinal menos confiável")
    return al


def placar_resumo(hist):
    pl = hist.get("placar") or []
    validos = [p for p in pl if p.get("resultado") in ("acerto", "erro")]
    ac = sum(1 for p in validos if p["resultado"] == "acerto")
    seq, tipo = 0, None
    for p in reversed(validos):
        if tipo is None:
            tipo = p["resultado"]
        if p["resultado"] != tipo:
            break
        seq += 1
    return {"acertos": ac, "n": len(validos), "taxa": ac / len(validos) if validos else None,
            "sequencia": seq, "tipo_sequencia": tipo, "entradas": pl[-30:]}


def registra_fechamento(hist, ctx, hoje):
    w, v = ctx.get("wdo") or {}, ctx.get("vies") or {}
    ref = w.get("ajuste_ref_sessao") or w.get("ajuste_anterior")  # ajuste do pregão anterior ao de hoje
    fech = w.get("ultimo")
    if not (dia_util(hoje) and fech and ref):
        return None
    mov = fech - ref
    if not v:
        res = None
    elif v["direcao"] == "neutro":
        res = "neutro"
    else:
        res = "acerto" if (mov > 0) == (v["score"] > 0) and abs(mov) > 0.5 else "erro"
    entrada = {"data": hoje.isoformat(), "score": v.get("score"), "direcao": v.get("direcao"),
               "forca": v.get("forca"), "confianca": v.get("confianca"), "ajuste_ref": ref,
               "abertura": w.get("abertura"), "fechamento": fech, "maxima": w.get("maxima"),
               "minima": w.get("minima"), "mov": round(mov, 1), "mov_pct": round(mov / ref * 100, 3),
               "resultado": res}
    pl = [p for p in hist.setdefault("placar", []) if p["data"] != entrada["data"]]
    pl.append(entrada)
    hist["placar"] = pl[-250:]
    return entrada


# ------------------------------------------------------------------ principal
def roda(modo):
    t = agora()
    hoje = t.date()
    if modo == "auto":
        modo = modo_auto(t)
    erros = []
    anterior = jload(BRIEFING, {}) or {}
    # pregão-alvo: o de hoje até as 18h; depois do fechamento (ou sem pregão hoje), o próximo
    alvo = pregao_alvo(t)
    vespera = alvo != hoje
    mesmo_pregao = anterior.get("pregao", anterior.get("data")) == alvo.isoformat()
    if modo == "atualizar" and mesmo_pregao and anterior.get("narrativa"):
        modo_texto = "atualizar"
    else:
        modo_texto = "briefing"  # manhã, véspera (fechamento) ou primeiro texto deste pregão
    ref_b3 = util_anterior(alvo)
    ref_b3 = datetime(ref_b3.year, ref_b3.month, ref_b3.day, 18, 0, tzinfo=BRT)

    series = mercado.coleta_yahoo(erros)
    ativos = {k: mercado.resumo_ativo(s, ref_b3) for k, s in series.items() if s["mostrar"]}
    hist = jload(HIST, {"wdo": {}, "placar": []})
    hm = t.hour * 60 + t.minute
    balde = "0645" if (hm < 8 * 60 or vespera) else "0845"
    hora_sinal = (6, 45) if balde == "0645" else (8, 45)
    guard = hist.setdefault("calib", {}).setdefault(balde, {})
    for l in mercado.linhas_calibracao(series, hoje if not vespera else alvo, hora_sinal):
        guard[l["data"]] = l
    for k in sorted(guard)[:-250]:
        del guard[k]
    calib = mercado.calibra([guard[k] for k in sorted(guard)])
    if calib:
        calib["hora_sinal"] = "%02d:%02d" % hora_sinal
    reg = mercado.regime(series)
    amp_brl = mercado.amplitude_b3(series, alvo)
    vies_do_dia = anterior.get("vies") if anterior.get("pregao", anterior.get("data")) == hoje.isoformat() else None
    if modo_texto == "briefing" or not anterior.get("vies"):
        vies = mercado.vies(series, ref_b3, t, calib)
    else:
        vies = anterior["vies"]

    local, wdo = {}, {}
    try:
        wdo = processa_wdo(mercado.coleta_wdo(), hist)
    except Exception as e:  # noqa: BLE001
        erros.append("B3 WDO: %s" % e)
    for chave, fn in (("win", mercado.coleta_win), ("di", lambda: mercado.coleta_di(hoje)),
                      ("ptax", lambda: mercado.coleta_ptax(hoje))):
        try:
            local[chave] = fn()
        except Exception as e:  # noqa: BLE001
            erros.append("%s: %s" % (chave.upper(), e))
    amp = amplitude(hist, amp_brl, wdo.get("fechamento_ontem") or wdo.get("ultimo"))
    if wdo and vies and wdo.get("fechamento_ontem") and wdo.get("pre_abertura"):
        wdo["abertura_estimada"] = round(wdo["fechamento_ontem"] * (1 + vies["gap_estimado_pct"] / 100) * 2) / 2
    elif mesmo_pregao and (anterior.get("wdo") or {}).get("abertura_estimada"):
        wdo["abertura_estimada"] = anterior["wdo"]["abertura_estimada"]
    brl = series.get("brl")
    if wdo.get("pre_abertura") and wdo.get("fechamento_ontem") and brl and brl["intra"]:
        recente = t.timestamp() - brl["intra"][-1][0] < 45 * 60
        mov = (ativos.get("brl") or {}).get("desde_b3")
        if recente and mov is not None:
            wdo["offshore_pct"] = round(mov, 3)
            wdo["abertura_offshore"] = round(wdo["fechamento_ontem"] * (1 + mov / 100) * 2) / 2

    dias_agenda = [hoje, alvo] if vespera else [hoje, util_seguinte(hoje)]
    ev = agenda.monta(dias_agenda, erros)
    desde = noticias.janela(t, ref_b3)
    nots = noticias.coleta(desde, t, erros)

    ctx = {"gerado": t.isoformat(), "data": hoje.isoformat(), "data_extenso": data_extenso(hoje),
           "pregao": alvo.isoformat(), "pregao_extenso": data_extenso(alvo), "vespera": vespera,
           "modo": modo, "feriado": feriado(hoje) if hoje.weekday() < 5 else "fim de semana",
           "proximo_pregao": alvo.isoformat(), "ref_b3": ref_b3.isoformat(),
           "ativos": ativos, "vies": vies, "calib": calib, "regime": reg, "wdo": wdo, "amplitude": amp,
           "local": local, "agenda": ev, "noticias": nots}
    ctx["niveis"] = niveis(wdo, amp, local.get("ptax"))
    ctx["atencao"] = alertas(alvo, ctx)

    # fechamento do dia: placar com o viés da MANHÃ (antes de gerar a véspera)
    if modo == "fechamento":
        ent = registra_fechamento(hist, {"wdo": wdo, "vies": vies_do_dia}, hoje)
        if ent:
            ctx["fechamento"] = {"entrada": ent}
    elif anterior.get("fechamento") and anterior.get("data") == hoje.isoformat():
        ctx["fechamento"] = anterior["fechamento"]
    ctx["placar"] = placar_resumo(hist)

    # narrativa e voz (o áudio leva o nome do pregão-alvo)
    if modo_texto == "briefing":
        nar = narrativa.gera(ctx, erros)
        ctx["narrativa"] = nar
        ctx["audio"] = voz.gera(nar["roteiro"], "briefing-%s" % alvo.isoformat(), erros)
    else:
        ctx["narrativa"] = anterior.get("narrativa")
        ctx["audio"] = anterior.get("audio")
        resumos = {n["link"]: n for n in anterior.get("noticias") or [] if n.get("resumo")}
        for n in nots:
            if n["link"] in resumos:
                n.update({k: resumos[n["link"]][k] for k in ("resumo", "efeito", "destaque") if k in resumos[n["link"]]})
    ctx["wdo_sessoes"] = [{"data": k, **{kk: v.get(kk) for kk in ("abertura", "maxima", "minima", "ultimo", "ajuste")}}
                          for k, v in sorted((hist.get("wdo") or {}).items())[-30:]]
    ctx["erros"] = erros
    ctx["atualizado"] = agora().isoformat()
    jsave(BRIEFING, ctx)
    jsave(HIST, hist)
    if modo_texto == "briefing":
        jsave(os.path.join(DADOS, "arquivo", "%s-%s.json" % (hoje.isoformat(), modo)), ctx)
    return ctx


def audicao_vozes():
    """Cria as vozes candidatas no ElevenLabs e publica docs/vozes/ para o usuário ouvir e escolher."""
    from . import elevenlabs
    from .util import DOCS
    erros = []
    pasta = os.path.join(DOCS, "vozes")
    if not elevenlabs.chave():
        print("ELEVENLABS_API_KEY ausente: cadastre o segredo no GitHub.")
        return
    cands = elevenlabs.audicao(pasta, erros)
    for c in cands:  # versão com o efeito "de sistema", sem gastar créditos
        orig = os.path.join(pasta, c["arquivo"])
        fx = orig.replace(".mp3", "-efeito.mp3")
        import shutil as _sh
        _sh.copyfile(orig, fx)
        c["arquivo_efeito"] = os.path.basename(fx) if voz.aplica_efeito(fx, "leve") else None
    jsave(os.path.join(pasta, "vozes.json"), {"gerado": agora().isoformat(), "candidatas": cands, "erros": erros})
    print("vozes:", len(cands), "erros:", erros)


def limpa_vozes():
    """Apaga da conta ElevenLabs as candidatas da audição que não foram escolhidas."""
    from . import elevenlabs
    from .util import DOCS
    pasta = os.path.join(DOCS, "vozes")
    dados = jload(os.path.join(pasta, "vozes.json"), {}) or {}
    escolhida = voz.config().get("voice_id")
    if not escolhida:
        print("Nenhuma voz escolhida em jarvis/voz.json; nada apagado.")
        return
    ficam, log = [], []
    for c in dados.get("candidatas", []):
        if c.get("voice_id") == escolhida:
            ficam.append(c)
            continue
        try:
            r = elevenlabs.apaga_voz(c.get("voice_id"), escolhida)
        except Exception as e:  # noqa: BLE001
            r = "erro: %s" % e
            ficam.append(c)
        log.append("%s: %s" % (c.get("id"), r))
        if r.startswith("apagada"):
            for k in ("arquivo", "arquivo_efeito"):
                f = c.get(k) and os.path.join(pasta, c[k])
                if f and os.path.exists(f):
                    os.remove(f)
    dados.update(candidatas=ficam, limpeza={"quando": agora().isoformat(), "resultado": log})
    jsave(os.path.join(pasta, "vozes.json"), dados)
    print("limpeza:", "; ".join(log))


def main(argv=None):
    ap = argparse.ArgumentParser(description="J.A.R.V.I.S. Canarinho")
    ap.add_argument("--modo", default="auto", choices=["auto", "briefing", "atualizar", "fechamento", "vozes", "limpar-vozes"])
    a = ap.parse_args(argv)
    if a.modo == "vozes":
        audicao_vozes()
        return
    if a.modo == "limpar-vozes":
        limpa_vozes()
        return
    ctx = roda(a.modo)
    nar = ctx.get("narrativa") or {}
    print("[%s] modo=%s cérebro=%s viés=%s erros=%d" % (
        ctx["atualizado"], ctx["modo"], nar.get("cerebro"), (ctx.get("vies") or {}).get("score"), len(ctx["erros"])))
    for e in ctx["erros"]:
        print("  aviso:", e)
