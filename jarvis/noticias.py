"""Notícias: RSS de câmbio/economia, filtradas pelo que mexe com dólar x real."""
import html
import re
import unicodedata
import urllib.parse
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

from .util import BRT, http

GNEWS = "https://news.google.com/rss/search?q=%s&hl=pt-BR&gl=BR&ceid=BR:pt-419"
FEEDS = [
    ("Investing.com", "https://br.investing.com/rss/news_1.rss", 2.0),
    ("Investing.com", "https://br.investing.com/rss/news_14.rss", 0.5),
    ("Investing.com", "https://br.investing.com/rss/news_95.rss", 0.5),
    ("InfoMoney", "https://www.infomoney.com.br/feed/", 0.0),
    ("Money Times", "https://www.moneytimes.com.br/feed/", 0.0),
    ("Google Notícias", GNEWS % urllib.parse.quote("dólar OR câmbio when:1d"), 1.0),
    ("Google Notícias", GNEWS % urllib.parse.quote("Copom OR Selic OR \"Banco Central\" when:1d"), 0.0),
    ("Google Notícias", GNEWS % urllib.parse.quote("fiscal OR arcabouço OR \"Ministério da Fazenda\" when:1d"), 0.0),
]

TAGS = [
    ("Câmbio", 3.0, ["dolar", "cambio", "ptax", "moeda", "real se", "real fren", "divisa", "wdo"]),
    ("BC/Juros", 2.5, ["copom", "selic", "banco central", "galipolo", "juros futuros", "curva de juros", " di ", "focus"]),
    ("Fiscal", 2.5, ["fiscal", "arcabouco", "divida publica", "fazenda", "durigan", "trabuco", "gastos",
                     "orcamento", "meta de primario", "tesouro nacional", "superavit", "deficit"]),
    ("Fed/EUA", 2.0, ["fed ", "federal reserve", "treasur", "payroll", "inflacao nos eua", "eua", "juros americanos",
                      "wall street", "casa branca"]),
    ("Política", 1.5, ["lula", "congresso", "senado", "camara", "eleic", "stf", "planalto", "ministro"]),
    ("Commodities", 1.0, ["petroleo", "brent", "minerio", "soja", "commodit", "ouro", "opep"]),
    ("Global", 1.0, ["china", "europa", "bce", "japao", "guerra", "tarifa", "geopolit", "ucrania", "oriente medio"]),
]


def _norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _texto(s):
    s = re.sub(r"<!\[CDATA\[|\]\]>", "", s or "")
    s = re.sub(r"<[^>]+>", " ", html.unescape(s))
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _data(s):
    s = (s or "").strip()
    try:
        return parsedate_to_datetime(s).astimezone(BRT)
    except (TypeError, ValueError):
        pass
    try:  # Investing: "2026-12-01 16:30:25" (horário de Brasília)
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=BRT)
    except ValueError:
        return None


def _tag(campo, item):
    m = re.search(r"<%s[^>]*>(.*?)</%s>" % (campo, campo), item, re.S)
    return m.group(1) if m else ""


def le_feed(nome, url, base, erros):
    try:
        xml = http(url, tries=2, timeout=20).decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        erros.append("Notícias %s: %s" % (nome, e))
        return []
    itens = []
    for it in re.findall(r"<item>(.*?)</item>", xml, re.S):
        titulo = _texto(_tag("title", it))
        link = _texto(_tag("link", it))
        fonte = _texto(_tag("source", it)) or _texto(_tag("author", it)) or nome
        if nome == "Google Notícias" and " - " in titulo:
            titulo, fonte = titulo.rsplit(" - ", 1)
        desc = _texto(_tag("description", it))
        if nome == "Google Notícias":
            desc = ""  # a descrição do Google repete o título
        itens.append({"titulo": titulo, "link": link, "fonte": fonte, "via": nome,
                      "quando": _data(_tag("pubDate", it)), "resumo_feed": (desc[:170].rsplit(" ", 1)[0] + "…") if len(desc) > 170 else desc, "_base": base})
    return itens


def _tokens(t):
    return set(w for w in re.findall(r"[a-z0-9]{3,}", _norm(t)))


def coleta(desde, agora_, erros, limite=14):
    todos = []
    for nome, url, base in FEEDS:
        todos += le_feed(nome, url, base, erros)
    escolhidos = []
    for n in todos:
        if not n["titulo"] or not n["quando"] or n["quando"] < desde or n["quando"] > agora_:
            continue
        txt = " " + _norm(n["titulo"] + " " + n["resumo_feed"]) + " "
        tags, pts = [], n["_base"]
        for tag, peso, chaves in TAGS:
            if any(k in txt for k in chaves):
                tags.append(tag)
                pts += peso
        # ouro, cripto e afins citam "dólar" mas pouco dizem sobre o real
        if re.match(r"\s*(ouro|prata|bitcoin|cripto|ether)", txt) and not any(
                k in txt for k in ("real", "brasil", "ibovespa", "b3", "fazenda", "copom")):
            pts -= 2.5
        if pts < 2.5:
            continue
        idade_h = (agora_ - n["quando"]).total_seconds() / 3600
        n["relevancia"] = round(pts * max(0.35, 1 - idade_h / 30), 2)
        n["tags"] = tags[:3]
        escolhidos.append(n)
    escolhidos.sort(key=lambda n: -n["relevancia"])
    final, vistos = [], []
    for n in escolhidos:
        tk = _tokens(n["titulo"])
        if any(len(tk & v) / max(1, len(tk | v)) >= 0.5 for v in vistos):
            continue
        vistos.append(tk)
        n.pop("_base", None)
        n["quando"] = n["quando"].isoformat()
        final.append(n)
        if len(final) >= limite:
            break
    return final


def janela(agora_, ref_b3):
    """Desde o fechamento anterior da B3 (no mínimo 14 h para trás)."""
    return min(ref_b3, agora_ - timedelta(hours=14))
