"""Mercado: Yahoo (exterior), B3 (WDO, WIN, DI1), BCB (PTAX), viés do dia e calibração."""
import bisect
import math
import statistics
import time
import urllib.parse
from datetime import datetime, timedelta

from .util import BRT, dia_util, http_json, util_anterior

YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s"
B3 = "https://cotacao.b3.com.br/mds/api/v1/DerivativeQuotation/%s"
PTAX = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/CotacaoDolarPeriodo("
        "dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)?@dataInicial='%s'"
        "&@dataFinalCotacao='%s'&$format=json")

# símbolo, chave, nome, tipo, mostrar no painel
ATIVOS = [
    ("DX-Y.NYB", "dxy", "DXY", "idx", True),
    ("BRL=X", "brl", "USD/BRL", "fx", True),
    ("MXN=X", "mxn", "USD/MXN", "fx", True),
    ("ZAR=X", "zar", "USD/ZAR", "fx", True),
    ("CLP=X", "clp", "USD/CLP", "fx", True),
    ("CNH=X", "cnh", "USD/CNH", "fx", True),
    ("EURUSD=X", "eur", "EUR/USD", "fx", True),
    ("JPY=X", "jpy", "USD/JPY", "fx", True),
    ("^TNX", "tnx", "Treasury 10a", "yld", True),
    ("ZN=F", "zn", "T-Note 10a fut", "idx", False),
    ("ES=F", "es", "S&P 500 fut", "idx", True),
    ("^VIX", "vix", "VIX", "idx", True),
    ("BZ=F", "brent", "Brent", "idx", True),
    ("HG=F", "cobre", "Cobre", "idx", True),
]

# Fatores do viés, sempre orientados para "positivo = pressão de ALTA no dólar contra o real"
FATORES = [
    ("em", "Emergentes (MXN, ZAR, CLP)", 0.40),
    ("dxy", "DXY (dólar global)", 0.20),
    ("juros", "Juros dos EUA (T-Note)", 0.15),
    ("risco", "Apetite a risco (S&P fut)", 0.15),
    ("cmd", "Commodities (Brent, cobre)", 0.10),
]
LIMIAR = 0.25  # composto mínimo para contar como sinal


# ------------------------------------------------------------------ Yahoo
def _yahoo(sym, rng, itv):
    d = http_json(YAHOO % (urllib.parse.quote(sym), rng, itv), tries=3)
    r = d["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    rows = []
    for i, t in enumerate(r.get("timestamp") or []):
        c = q["close"][i]
        if c is None:
            continue
        rows.append((t, q["open"][i], q["high"][i], q["low"][i], c))
    return r["meta"], rows


def coleta_yahoo(erros):
    series = {}
    for sym, chave, nome, tipo, mostrar in ATIVOS:
        try:
            _, dia = _yahoo(sym, "1y", "1d")
            imeta, intra = _yahoo(sym, "60d", "15m")
        except Exception as e:  # noqa: BLE001
            erros.append("Yahoo %s: %s" % (nome, e))
            continue
        series[chave] = {"sym": sym, "nome": nome, "tipo": tipo, "mostrar": mostrar,
                         "meta": imeta, "dia": dia, "intra": intra,
                         "_t": [r[0] for r in intra]}
        time.sleep(0.2)
    return series


def preco_em(s, ts, tolerancia=8 * 3600):
    """Último preço do intradiário com horário <= ts (dentro da tolerância)."""
    i = bisect.bisect_right(s["_t"], ts) - 1
    if i < 0 or ts - s["_t"][i] > tolerancia:
        return None
    return s["intra"][i][4]


def var(a, b, tipo):
    if a is None or b is None or not b:
        return None
    return (a - b) * 100 if tipo == "yld" else (a / b - 1) * 100


def resumo_ativo(s, ref_b3):
    tipo, dia, intra = s["tipo"], s["dia"], s["intra"]
    ultimo = s["meta"].get("regularMarketPrice") or (intra[-1][4] if intra else None)
    if tipo == "fx":  # no câmbio o "close" diário do Yahoo é a foto das 00h de Londres (= open)
        prev = dia[-1][1] if dia else None
        fech = [r[1] for r in dia[:-1]] + [ultimo]
    else:
        prev = s["meta"].get("previousClose") or (dia[-2][4] if len(dia) > 1 else None)
        fech = [r[4] for r in dia]
    na_b3 = preco_em(s, ref_b3.timestamp())
    mm20 = statistics.mean(fech[-20:]) if len(fech) >= 20 else None
    spark = [(t, c) for t, _, _, _, c in intra if t >= ref_b3.timestamp() - 3600]
    passo = max(1, len(spark) // 90)
    spark = spark[::passo] + ([spark[-1]] if spark and spark[-1] not in spark[::passo] else [])
    return {
        "nome": s["nome"], "tipo": tipo, "ultimo": ultimo,
        "var_dia": var(ultimo, prev, tipo), "desde_b3": var(ultimo, na_b3, tipo),
        "na_b3": na_b3, "var_5d": var(ultimo, fech[-6], tipo) if len(fech) > 6 else None,
        "mm20": mm20, "acima_mm20": (ultimo > mm20) if (mm20 and ultimo) else None,
        "spark": [[int(t), round(c, 6)] for t, c in spark],
        "hora": datetime.fromtimestamp(intra[-1][0], BRT).strftime("%H:%M") if intra else None,
    }


# ------------------------------------------------------------------ fatores e viés
def valores_fatores(series, t0, t1):
    def p(k):
        s = series.get(k)
        if not s:
            return None
        a, b = preco_em(s, t0), preco_em(s, t1)
        return var(b, a, "idx")
    em = [x for x in (p("mxn"), p("zar"), p("clp")) if x is not None]
    zn, es, br_, hg = p("zn"), p("es"), p("brent"), p("cobre")
    cmd = [x for x in (br_, hg) if x is not None]
    return {
        "em": statistics.mean(em) if em else None,
        "dxy": p("dxy"),
        "juros": -zn if zn is not None else None,
        "risco": -es if es is not None else None,
        "cmd": -statistics.mean(cmd) if cmd else None,
    }


def composto(vals, desvios):
    soma, pesos, contrib = 0.0, 0.0, {}
    for k, _, w in FATORES:
        v, sd = vals.get(k), desvios.get(k)
        if v is None or not sd:
            continue
        z = max(-3.0, min(3.0, v / sd))
        contrib[k] = z * w
        soma += z * w
        pesos += w
    return (soma / pesos if pesos else None), contrib


def _corr(xs, ys):
    if len(xs) < 3:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sx, sy = statistics.pstdev(xs), statistics.pstdev(ys)
    if not sx or not sy:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / (sx * sy * len(xs))


def linhas_calibracao(series, hoje, hora_sinal):
    """Para cada pregão dos ~60 dias de intradiário: fatores do exterior entre 18h da véspera e a hora
    do sinal, o dólar entre 18h e 9h15 (abertura) e entre 9h30 e 18h (pregão)."""
    brl = series.get("brl")
    if not brl or not brl["intra"]:
        return []
    ini = datetime.fromtimestamp(brl["intra"][0][0], BRT).date() + timedelta(days=1)
    hh, mm = hora_sinal
    out, d = [], hoje - timedelta(days=1)
    while d >= ini:
        if dia_util(d):
            a = util_anterior(d)
            ts = lambda dd, h, m_: datetime(dd.year, dd.month, dd.day, h, m_, tzinfo=BRT).timestamp()  # noqa: E731
            t0, ts_, ta, tb, t2 = ts(a, 18, 0), ts(d, hh, mm), ts(d, 9, 15), ts(d, 9, 30), ts(d, 18, 0)
            p0, pa, pb, p2 = (preco_em(brl, x) for x in (t0, ta, tb, t2))
            if None not in (p0, pa, pb, p2):
                f = valores_fatores(series, t0, ts_)
                out.append({"data": d.isoformat(), "f": f, "gap": var(pa, p0, "idx"), "dia": var(p2, pb, "idx")})
        d -= timedelta(days=1)
    return out[::-1]


def calibra(linhas):
    """Estatísticas do sinal sobre as linhas guardadas (o histórico cresce além dos 60 dias do Yahoo)."""
    if len(linhas) < 15:
        return None
    desvios = {}
    for k, _, _ in FATORES:
        xs = [l["f"].get(k) for l in linhas if l["f"].get(k) is not None]
        desvios[k] = statistics.pstdev(xs) if len(xs) >= 10 else None
    v = []
    for l in linhas:
        c, _ = composto(l["f"], desvios)
        if c is not None:
            v.append(dict(l, c=c))
    if len(v) < 15:
        return None
    den = sum(l["c"] ** 2 for l in v)
    beta = sum(l["c"] * l["gap"] for l in v) / den if den else 0.0

    def taxa(sel, campo):
        ok = [l for l in sel if abs(l[campo]) > 1e-9]
        if not ok:
            return None, 0
        return sum(1 for l in ok if (l[campo] > 0) == (l["c"] > 0)) / len(ok), len(ok)

    sinal = [l for l in v if abs(l["c"]) >= LIMIAR]
    forte = [l for l in v if abs(l["c"]) >= 0.75]
    gap_hit, gap_n = taxa(sinal, "gap")
    dia_hit, dia_n = taxa(sinal, "dia")
    forte_hit, forte_n = taxa(forte, "dia")
    cont = [l for l in v if abs(l["gap"]) > 0.05 and abs(l["dia"]) > 1e-9]
    cont_hit = (sum(1 for l in cont if (l["dia"] > 0) == (l["gap"] > 0)) / len(cont)) if cont else None
    return {
        "dias": len(v), "desde": v[0]["data"], "ate": v[-1]["data"], "desvios": desvios,
        "beta_gap": beta, "corr_gap": _corr([l["c"] for l in v], [l["gap"] for l in v]),
        "acerto_gap": gap_hit, "n_gap": gap_n, "acerto_dia": dia_hit, "n_dia": dia_n,
        "acerto_dia_forte": forte_hit, "n_forte": forte_n,
        "continuidade_gap": cont_hit, "n_cont": len(cont),
        "mov_medio_dia": statistics.mean(abs(l["dia"]) for l in v),
        "serie": [{"data": l["data"], "c": round(l["c"], 3), "gap": round(l["gap"], 3),
                   "dia": round(l["dia"], 3)} for l in v[-40:]],
    }


def vies(series, ref_b3, t_agora, calib):
    vals = valores_fatores(series, ref_b3.timestamp(), t_agora.timestamp())
    desvios = (calib or {}).get("desvios") or {}
    # sem calibração: desvio "típico" de cada fator no overnight (em %)
    padrao = {"em": 0.45, "dxy": 0.30, "juros": 0.20, "risco": 0.55, "cmd": 0.90}
    for k in padrao:
        desvios[k] = desvios.get(k) or padrao[k]
    c, contrib = composto(vals, desvios)
    if c is None:
        return None
    score = round(100 * math.tanh(c / 1.25))
    peso_total = sum(w for k, _, w in FATORES if k in contrib) or 1
    a_favor = sum(w for k, _, w in FATORES if k in contrib and contrib[k] * c > 0 and abs(contrib[k]) > 0.02)
    concordancia = a_favor / peso_total
    forca = "neutro" if abs(score) < 20 else ("moderado" if abs(score) < 50 else "forte")
    direcao = "neutro" if forca == "neutro" else ("alta" if score > 0 else "baixa")
    pontos = (abs(score) / 100) * 0.5 + concordancia * 0.3
    if calib and calib.get("acerto_gap"):
        pontos += max(0.0, calib["acerto_gap"] - 0.5) * 0.4
    confianca = "alta" if pontos >= 0.55 else ("média" if pontos >= 0.35 else "baixa")
    beta = (calib or {}).get("beta_gap") or 0.35
    return {
        "score": score, "composto": round(c, 3), "direcao": direcao, "forca": forca,
        "confianca": confianca, "concordancia": round(concordancia, 2),
        "gap_estimado_pct": round(beta * c, 3),
        "fatores": [{"chave": k, "nome": n, "peso": w,
                     "valor": None if vals.get(k) is None else round(vals[k], 3),
                     "contrib": None if k not in contrib else round(contrib[k], 3)}
                    for k, n, w in FATORES],
    }


def regime(series):
    s = series.get("brl")
    if not s or len(s["dia"]) < 60:
        return None
    ultimo = s["meta"].get("regularMarketPrice")
    fech = [r[1] for r in s["dia"][:-1]] + [ultimo]
    rets = [math.log(fech[i] / fech[i - 1]) for i in range(1, len(fech)) if fech[i - 1]]
    vols = [statistics.pstdev(rets[i - 20:i]) * math.sqrt(252) * 100 for i in range(20, len(rets) + 1)]
    vol = vols[-1]
    pct = sum(1 for x in vols if x <= vol) / len(vols) * 100
    mm = {n: statistics.mean(fech[-n:]) for n in (20, 50, 200) if len(fech) >= n}
    if ultimo > mm.get(20, ultimo) > mm.get(50, 0):
        tend = "alta"
    elif ultimo < mm.get(20, ultimo) < mm.get(50, 1e9):
        tend = "baixa"
    else:
        tend = "lateral"
    hi20, lo20 = max(fech[-20:]), min(fech[-20:])
    return {"ultimo": ultimo, "mm20": mm.get(20), "mm50": mm.get(50), "mm200": mm.get(200),
            "tendencia": tend, "vol20": vol, "vol_percentil": pct,
            "max20": hi20, "min20": lo20, "var_20d": (ultimo / fech[-21] - 1) * 100 if len(fech) > 21 else None}


def amplitude_b3(series, hoje, n=15):
    s = series.get("brl")
    if not s:
        return None
    dias = {}
    for t, o, h, l, c in s["intra"]:
        dt = datetime.fromtimestamp(t, BRT)
        if dt.date() < hoje and dia_util(dt.date()) and 9 <= dt.hour < 18 and h and l:
            d = dias.setdefault(dt.date(), [h, l])
            d[0], d[1] = max(d[0], h), min(d[1], l)
    amps = [(h - l) / ((h + l) / 2) * 100 for _, (h, l) in sorted(dias.items())][-n:]
    if len(amps) < 5:
        return None
    return {"media_pct": statistics.mean(amps), "mediana_pct": statistics.median(amps), "n": len(amps)}


# ------------------------------------------------------------------ B3 e BCB
def _b3(code):
    d = http_json(B3 % code, tries=3)
    futs = [s for s in d.get("Scty", []) if s.get("mkt", {}).get("cd") == "FUT"]
    return d["Msg"]["dtTm"], futs


def _oi(s):
    return s["asset"]["AsstSummry"].get("opnCtrcts") or 0


def _contrato(s, carimbo):
    q, a = s["SctyQtn"], s["asset"]["AsstSummry"]
    return {"contrato": s["symb"], "vencimento": a.get("mtrtyCode"), "carimbo": carimbo,
            "ajuste_anterior": q.get("prvsDayAdjstmntPric"), "abertura": q.get("opngPric"),
            "maxima": q.get("maxPric"), "minima": q.get("minPric"), "ultimo": q.get("curPrc"),
            "medio": q.get("avrgPric"), "limite_baixo": q.get("bottomLmtPric"),
            "limite_alto": q.get("topLmtPric"), "contratos_abertos": _oi(s),
            "negocios": a.get("tradQty"), "volume": a.get("traddCtrctsQty"),
            "financeiro": a.get("grssAmt")}


def coleta_wdo():
    carimbo, futs = _b3("WDO")
    if not futs:
        raise RuntimeError("B3 sem contratos WDO")
    futs.sort(key=_oi, reverse=True)
    info = _contrato(futs[0], carimbo)
    if len(futs) > 1:
        info["seguinte"] = _contrato(futs[1], carimbo)
    return info


def coleta_win():
    carimbo, futs = _b3("WIN")
    futs.sort(key=_oi, reverse=True)
    return _contrato(futs[0], carimbo) if futs else None


def coleta_di(hoje):
    carimbo, futs = _b3("DI1")
    alvo = []
    for s in futs:
        v = s["asset"]["AsstSummry"].get("mtrtyCode")
        if s["symb"].startswith("DI1F") and v:
            meses = (int(v[:4]) - hoje.year) * 12 + int(v[5:7]) - hoje.month
            if 12 <= meses <= 26:
                alvo.append(s)
    alvo.sort(key=_oi, reverse=True)
    return _contrato(alvo[0], carimbo) if alvo else None


def coleta_ptax(hoje):
    ini = hoje - timedelta(days=10)
    d = http_json(PTAX % (ini.strftime("%m-%d-%Y"), hoje.strftime("%m-%d-%Y")), tries=2)
    v = d.get("value") or []
    if not v:
        return None
    u = v[-1]
    return {"venda": u["cotacaoVenda"], "compra": u["cotacaoCompra"], "data": u["dataHoraCotacao"][:10],
            "anterior": v[-2]["cotacaoVenda"] if len(v) > 1 else None}
