"""Utilidades: HTTP, datas/feriados da B3, JSON e formatação em pt-BR."""
import json
import os
import time
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

BRT = ZoneInfo("America/Sao_Paulo")
ET = ZoneInfo("America/New_York")
UA = "Mozilla/5.0"  # o Yahoo recusa UAs de bibliotecas e de navegador completo (429)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(RAIZ, "docs")
DADOS = os.path.join(DOCS, "data")
AUDIO = os.path.join(DOCS, "audio")

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def http(url, tries=3, timeout=25, headers=None, data=None):
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"}
    h.update(headers or {})
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=h, data=data)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            err = e
            if "429" in str(e) and i == tries - 1:
                break
            time.sleep(1.5 * (i + 1))
    raise RuntimeError("%s → %s" % (url.split("?")[0][:90], err))


def http_json(url, **kw):
    return json.loads(http(url, **kw))


def jload(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def jsave(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"), default=str)
    os.replace(tmp, path)


def agora():
    return datetime.now(BRT)


# ------------------------------------------------------------------ calendário B3
def pascoa(ano):
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = ((h + l - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def feriados_b3(ano):
    p = pascoa(ano)
    f = {
        date(ano, 1, 1): "Confraternização Universal",
        p - timedelta(days=48): "Carnaval",
        p - timedelta(days=47): "Carnaval",
        p - timedelta(days=2): "Sexta-feira Santa",
        date(ano, 4, 21): "Tiradentes",
        date(ano, 5, 1): "Dia do Trabalho",
        p + timedelta(days=60): "Corpus Christi",
        date(ano, 9, 7): "Independência",
        date(ano, 10, 12): "Nossa Senhora Aparecida",
        date(ano, 11, 2): "Finados",
        date(ano, 11, 15): "Proclamação da República",
        date(ano, 11, 20): "Consciência Negra",
        date(ano, 12, 24): "Véspera de Natal",
        date(ano, 12, 25): "Natal",
        date(ano, 12, 31): "Último dia do ano (sem pregão)",
    }
    return f


def feriado(d):
    return feriados_b3(d.year).get(d)


def dia_util(d):
    return d.weekday() < 5 and not feriado(d)


def util_anterior(d):
    d -= timedelta(days=1)
    while not dia_util(d):
        d -= timedelta(days=1)
    return d


def util_seguinte(d):
    d += timedelta(days=1)
    while not dia_util(d):
        d += timedelta(days=1)
    return d


def ultimo_util_mes(d):
    prox = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    u = prox - timedelta(days=1)
    while not dia_util(u):
        u -= timedelta(days=1)
    return u


def pregao_alvo(t):
    """O pregão que importa agora: o de hoje até as 18h; depois disso (ou em dia sem pregão), o próximo."""
    d = t.date()
    return d if (dia_util(d) and t.hour < 18) else util_seguinte(d)


def fechamento_b3_anterior(t):
    """18:00 BRT do último pregão encerrado antes de t."""
    d = t.date()
    if not (dia_util(d) and t.hour >= 18):
        d = util_anterior(d)
    return datetime(d.year, d.month, d.day, 18, 0, tzinfo=BRT)


def data_extenso(d):
    return "%s, %d de %s" % (DIAS[d.weekday()], d.day, MESES[d.month - 1])


# ------------------------------------------------------------------ formatação
def br(v, casas=2, sinal=False):
    if v is None:
        return "—"
    s = ("{:+,.%df}" if sinal else "{:,.%df}") % casas
    s = s.format(v)
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def pct_fala(v, casas=2):
    """Porcentagem para leitura em voz: 0,32% → '0,32%'; arredonda o ruído."""
    if v is None:
        return "sem dado"
    return br(abs(v), casas) + "%"


def pts_fala(v):
    """Pontos do WDO para a fala: mantém o meio ponto (5.621,5) e arredonda o resto."""
    if v is None:
        return "sem dado"
    m = round(v * 2) / 2
    return br(m, 1) if m != int(m) else br(m, 0)


def hora_fala(dt):
    if dt.minute == 0:
        return "%d horas" % dt.hour if dt.hour != 1 else "1 hora"
    return "%d e %02d" % (dt.hour, dt.minute)
