"""Agenda econômica: Nasdaq (com resultado e consenso), Forex Factory (impacto), IBGE e BCB."""
import html
import re
from datetime import datetime, timedelta, timezone

from .util import BRT, DADOS, ET, http_json, jload, jsave

NASDAQ = "https://api.nasdaq.com/api/calendar/economicevents?date=%s"
FF = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
IBGE = "https://servicodados.ibge.gov.br/api/v3/calendario/?de=%s&ate=%s&qtd=100"

PAISES = {"United States": "US", "Brazil": "BR", "Euro Zone": "EU", "China": "CN", "Japan": "JP",
          "Mexico": "MX", "Germany": "DE", "United Kingdom": "UK", "Chile": "CL", "Canada": "CA"}
BANDEIRA = {"US": "🇺🇸", "BR": "🇧🇷", "EU": "🇪🇺", "CN": "🇨🇳", "JP": "🇯🇵", "MX": "🇲🇽",
            "DE": "🇩🇪", "UK": "🇬🇧", "CL": "🇨🇱", "CA": "🇨🇦", "ALL": "🌐"}

# (regex no nome em inglês, importância, nome em português, efeito de surpresa positiva no USD)
# efeito: +1 = número acima do consenso tende a fortalecer o dólar; -1 = o contrário; 0 = ambíguo
REGRAS = [
    (r"holiday", "média", "Feriado (mercado fechado ou com horário reduzido)", 0),
    (r"nonfarm payrolls", "alta", "Payroll (criação de vagas)", 1),
    (r"unemployment rate", "alta", "Taxa de desemprego", -1),
    (r"average hourly earnings", "alta", "Salário médio por hora", 1),
    (r"^core cpi|core consumer price", "alta", "CPI núcleo (inflação)", 1),
    (r"^cpi|consumer price index", "alta", "CPI (inflação ao consumidor)", 1),
    (r"core pce", "alta", "PCE núcleo (inflação)", 1),
    (r"pce price", "alta", "PCE (inflação)", 1),
    (r"fed interest rate decision|fomc statement|interest rate decision", "alta", "Decisão de juros", 1),
    (r"fomc press conference", "alta", "Coletiva do Fed", 0),
    (r"fomc meeting minutes|fomc minutes", "alta", "Ata do FOMC", 0),
    (r"copom", "alta", "Copom", 0),
    (r"ipca", "alta", "IPCA (inflação)", 0),
    (r"gdpnow", "baixa", "GDPNow (Fed de Atlanta)", 1),
    (r"gdp", "alta", "PIB", 1),
    (r"retail sales", "alta", "Vendas no varejo", 1),
    (r"\bism (manufacturing|non-manufacturing|services) pmi", "alta", "ISM PMI", 1),
    (r"jolts", "alta", "JOLTS (vagas em aberto)", 1),
    (r"initial jobless claims", "média", "Pedidos de seguro-desemprego", -1),
    (r"adp nonfarm|adp employment", "média", "ADP (emprego privado)", 1),
    (r"^ppi|producer price", "média", "PPI (preços ao produtor)", 1),
    (r"michigan", "média", "Confiança do consumidor (Michigan)", 1),
    (r"conference board|cb consumer confidence", "média", "Confiança do consumidor (Conference Board)", 1),
    (r"durable goods", "média", "Bens duráveis", 1),
    (r"(fed chair|powell|fed chairman).*speaks", "alta", "Fala do presidente do Fed", 0),
    (r"fomc member|fed .*speaks|fed's", "média", "Fala de dirigente do Fed", 0),
    (r"beige book", "média", "Livro Bege do Fed", 0),
    (r"\bism\b", "média", "ISM (componentes)", 1),
    (r"s&p global .*pmi|manufacturing pmi|services pmi|composite pmi", "baixa", "PMI", 1),
    (r"focus", "média", "Boletim Focus", 0),
    (r"trade balance", "média", "Balança comercial", 0),
    (r"current account|foreign direct investment", "média", "Conta corrente / IDP", 0),
    (r"budget balance|primary|gross debt|net debt|federal tax revenue", "média", "Fiscal (resultado/dívida)", 0),
    (r"industrial production", "média", "Produção industrial", 1),
    (r"unemployment", "média", "Desemprego", -1),
    (r"ecb .*speaks|lagarde", "média", "Fala do BCE", 0),
    (r"crude oil inventories|eia", "baixa", "Estoques de petróleo", 0),
    (r"treasury|bond auction|note auction|bill auction", "baixa", "Leilão do Tesouro", 0),
]
PAISES_FOCO = {"US", "BR", "EU", "CN"}


def classifica(nome, pais):
    n = nome.lower()
    for rx, imp, pt, ef in REGRAS:
        if re.search(rx, n):
            if pais not in PAISES_FOCO:
                imp = "média" if imp == "alta" and "interest rate" in n else "baixa"
            elif pais in ("EU", "CN") and imp == "alta" and "interest rate" not in n:
                imp = "média"
            if pt == "Decisão de juros":
                pt = {"US": "Fed: decisão de juros", "BR": "Copom: decisão da Selic",
                      "EU": "BCE: decisão de juros", "JP": "BoJ: decisão de juros",
                      "MX": "Banxico: decisão de juros", "UK": "BoE: decisão de juros",
                      "CL": "BC do Chile: decisão de juros"}.get(pais, pt)
            return imp, pt, ef
    return ("baixa" if pais in PAISES_FOCO else None), None, 0


# Como cada tipo de evento costuma mexer no WDO (positivo = dólar sobe contra o real)
IMPACTO_ESPECIFICO = [
    (r"payroll|nonfarm", "Payroll forte (acima do consenso) fortalece o dólar lá fora e tende a puxar o WDO para cima; fraco alivia. É o dado que mais mexe no mês."),
    (r"cpi|pce|ppi", "Inflação americana acima do consenso adia cortes do Fed, sobe os Treasuries e tende a puxar o WDO para cima; abaixo, alivia."),
    (r"decisão de juros|fed:|fomc|coletiva do fed|presidente do fed", "Fed mais duro que o esperado (juros altos por mais tempo) fortalece o dólar e pressiona o WDO para cima; tom brando alivia. Volatilidade alta no anúncio."),
    (r"copom", "Copom mais duro (Selic alta por mais tempo) aumenta o diferencial de juros e tende a fortalecer o real (WDO para baixo); corte ou tom brando, o contrário."),
    (r"ipca", "IPCA acima do consenso eleva os juros futuros; em geral fortalece o real (WDO para baixo), mas se vier junto com ruído fiscal o dólar pode subir."),
    (r"pib", "PIB acima do consenso sustenta juros altos por mais tempo e tende a favorecer o real (WDO para baixo); abaixo do consenso, o contrário."),
    (r"fiscal|resultado|dívida", "Resultado fiscal pior que o esperado aumenta o prêmio de risco do Brasil e tende a puxar o WDO para cima; melhor, alivia."),
    (r"focus", "Revisões do Focus para Selic, inflação e câmbio mexem nos juros futuros e no WDO; costuma ser efeito pequeno."),
    (r"seguro-desemprego|desemprego", "Desemprego ou pedidos de auxílio acima do consenso (economia mais fraca) enfraquecem o dólar lá fora e aliviam o WDO; abaixo, pressionam."),
    (r"adp|jolts|ism|varejo|confiança|bens duráveis|produção industrial|pmi", "Dado americano acima do consenso fortalece o dólar e tende a puxar o WDO para cima; abaixo, alivia. Efeito moderado, maior quando surpreende muito."),
    (r"bce|zona do euro|cpi núcleo", "Mexe no euro, o maior peso do DXY: euro forte (BCE duro, inflação alta) derruba o DXY e alivia o WDO; euro fraco, o contrário."),
    (r"petróleo", "Estoques mexem no petróleo; petróleo em alta costuma favorecer o real (WDO para baixo). Efeito pequeno."),
    (r"leilão do tesouro", "Leilão com demanda fraca sobe os rendimentos dos Treasuries e tende a fortalecer o dólar; efeito pequeno."),
    (r"feriado", "Liquidez menor lá fora: menos referência para o real e movimentos que podem exagerar."),
]


def impacto(e):
    n = e["evento"].lower()
    if e["pais"] == "CN":
        return "China mais forte ajuda commodities e moedas emergentes: tende a fortalecer o real (WDO para baixo)."
    if e["pais"] in ("EU", "DE"):
        return "Mexe no euro, o maior peso do DXY: euro forte (dado ou BCE mais duro) derruba o DXY e alivia o WDO; euro fraco, o contrário. Efeito indireto."
    if e["pais"] == "US" and re.search(r"pib", n):
        return "PIB americano acima do consenso fortalece o dólar lá fora e tende a puxar o WDO para cima; abaixo, alivia."
    for rx, txt in IMPACTO_ESPECIFICO:
        if re.search(rx, n):
            return txt
    if e["pais"] == "US":
        return "Surpresa positiva tende a fortalecer o dólar lá fora (WDO para cima); negativa, o contrário."
    if e["pais"] == "BR":
        return "Dado local: surpresa mexe primeiro nos juros futuros e, por tabela, no real."
    return ""


def _num(s):
    if not s:
        return None
    m = re.match(r"^\s*(-?[\d.,]+)\s*([%KMBT]?)", s.replace(",", ""))
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def _limpa(s):
    s = html.unescape(s or "").replace("\xa0", " ").strip()
    return "" if s in ("&nbsp;", "-") else s


# eventos que só saem num dia da semana: servem para conferir a data que a Nasdaq devolve
MARCADORES = [(r"bcb focus", 0), (r"redbook", 1), (r"mba mortgage applications", 2),
              (r"initial jobless claims", 3), (r"baker hughes", 4)]


def _linhas_nasdaq(dia):
    d = http_json(NASDAQ % dia.isoformat(), headers={"Accept": "application/json"})
    return (d.get("data") or {}).get("rows") or []


def _coerente(rows, dia):
    ok = ruim = 0
    for r in rows:
        n = (r.get("eventName") or "").lower()
        for rx, wd in MARCADORES:
            if re.search(rx, n):
                if wd == dia.weekday():
                    ok += 1
                else:
                    ruim += 1
    return ok - ruim


def nasdaq(dia, erros):
    """A API da Nasdaq devolve, para date=D, os eventos de D-1; confere pelos marcadores semanais."""
    try:
        rows = _linhas_nasdaq(dia + timedelta(days=1))
        if _coerente(rows, dia) < 0:
            alt = _linhas_nasdaq(dia)
            if _coerente(alt, dia) > _coerente(rows, dia):
                rows = alt
    except Exception as e:  # noqa: BLE001
        erros.append("Agenda Nasdaq %s: %s" % (dia.isoformat(), e))
        return []
    ev = []
    for r in rows:
        pais = PAISES.get(r.get("country"))
        if not pais:
            continue
        nome = _limpa(r.get("eventName"))
        imp, pt, ef = classifica(nome, pais)
        if not imp or (imp == "baixa" and not pt):
            continue
        hora = (r.get("gmt") or "").strip()
        if re.match(r"^\d{1,2}:\d{2}$", hora):
            hh, mm = map(int, hora.split(":"))
            quando = datetime(dia.year, dia.month, dia.day, hh, mm, tzinfo=ET).astimezone(BRT)
            dia_todo = False
        else:
            quando = datetime(dia.year, dia.month, dia.day, 0, 0, tzinfo=BRT)
            dia_todo = True
        atual, cons, ant = _limpa(r.get("actual")), _limpa(r.get("consensus")), _limpa(r.get("previous"))
        surpresa = None
        if atual and cons and _num(atual) is not None and _num(cons) is not None:
            diff = _num(atual) - _num(cons)
            surpresa = "acima" if diff > 0 else ("abaixo" if diff < 0 else "em linha")
        ev.append({"quando": quando.isoformat(), "dia_todo": dia_todo, "pais": pais,
                   "bandeira": BANDEIRA.get(pais, ""), "evento": pt or nome, "original": nome,
                   "importancia": imp, "atual": atual, "consenso": cons, "anterior": ant,
                   "surpresa": surpresa, "efeito_surpresa": ef, "fonte": "Nasdaq"})
    return ev


def forex_factory(erros):
    cache_path = DADOS + "/cache_ff.json"
    cache = jload(cache_path, {}) or {}
    import time
    if time.time() - cache.get("_t", 0) > 4 * 3600:
        try:
            itens = http_json(FF, tries=1)
            cache = {"_t": time.time(), "itens": itens}
            jsave(cache_path, cache)
        except Exception as e:  # noqa: BLE001
            erros.append("Forex Factory (impactos; usando cache se houver): %s" % e)
    return cache.get("itens") or []


def ibge(ini, fim, erros):
    try:
        d = http_json(IBGE % (ini.strftime("%m-%d-%Y"), fim.strftime("%m-%d-%Y")))
    except Exception as e:  # noqa: BLE001
        erros.append("IBGE: %s" % e)
        return []
    ev = []
    for x in d.get("items", []):
        dt = datetime.strptime(x["data_divulgacao"], "%d/%m/%Y %H:%M:%S")
        dt = dt.replace(tzinfo=timezone.utc).astimezone(BRT)  # IBGE publica em UTC
        tit = x["titulo"]
        imp = "alta" if re.search(r"IPCA|Contas Nacionais", tit) else (
            "média" if re.search(r"Industrial Mensal: Produção Física - Brasil|Comércio|Serviços|PNAD Contínua Mensal", tit)
            else "baixa")
        ev.append({"quando": dt.isoformat(), "dia_todo": False, "pais": "BR", "bandeira": BANDEIRA["BR"],
                   "evento": tit, "original": tit, "importancia": imp, "atual": "", "consenso": "",
                   "anterior": "", "surpresa": None, "efeito_surpresa": 0, "fonte": "IBGE"})
    return ev


def monta(dias, erros):
    dias = sorted(set(dias))
    hoje, amanha = dias[0], dias[-1]
    ev = []
    for d in dias:
        ev += nasdaq(d, erros)
    # Forex Factory: sobe para "alta" o que ela marca como High no mesmo horário e país
    altos = set()
    mapa_ff = {"USD": "US", "EUR": "EU", "CNY": "CN", "JPY": "JP", "BRL": "BR"}
    for x in forex_factory(erros):
        if x.get("impact") == "High" and x.get("country") in mapa_ff:
            try:
                t = datetime.fromisoformat(x["date"]).astimezone(BRT)
                altos.add((mapa_ff[x["country"]], t.strftime("%Y-%m-%dT%H:%M")))
            except (KeyError, ValueError):
                pass
    for e in ev:
        if (e["pais"], e["quando"][:16]) in altos and e["importancia"] != "alta":
            e["importancia"] = "alta"
            e["ff_alto"] = True
    # IBGE só onde a Nasdaq não tem evento brasileiro no mesmo horário
    br_horas = {e["quando"][:16] for e in ev if e["pais"] == "BR"}
    for e in ibge(hoje, amanha, erros):
        if e["quando"][:16] not in br_horas and e["importancia"] != "baixa":
            ev.append(e)
    # Focus às segundas, se a Nasdaq não trouxe
    for d in dias:
        if d.weekday() == 0 and not any("Focus" in e["evento"] and e["quando"][:10] == d.isoformat() for e in ev):
            ev.append({"quando": datetime(d.year, d.month, d.day, 8, 25, tzinfo=BRT).isoformat(),
                       "dia_todo": False, "pais": "BR", "bandeira": BANDEIRA["BR"], "evento": "Boletim Focus",
                       "original": "Focus", "importancia": "média", "atual": "", "consenso": "", "anterior": "",
                       "surpresa": None, "efeito_surpresa": 0, "fonte": "BCB"})
    # agrupa o mesmo indicador no mesmo horário (ex.: CPI mensal e anual) numa linha só
    ordem = {"alta": 0, "média": 1, "baixa": 2}
    ev.sort(key=lambda e: (e["quando"], ordem[e["importancia"]]))
    grupos = {}
    for e in ev:
        k = (e["pais"], e["quando"][:16], e["evento"])
        if k not in grupos:
            e["extras"] = []
            grupos[k] = e
        elif e["original"].lower() != grupos[k]["original"].lower() or e["atual"] or e["consenso"]:
            grupos[k]["extras"].append({kk: e[kk] for kk in ("original", "atual", "consenso", "anterior", "surpresa")})
    ev = list(grupos.values())
    for e in ev:
        e["impacto"] = impacto(e)
    # baixa importância só entra para EUA/Brasil
    return [e for e in ev if e["importancia"] != "baixa" or e["pais"] in ("US", "BR")]
