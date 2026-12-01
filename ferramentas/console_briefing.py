#!/usr/bin/env python3
"""Converte o briefing publicado (data/briefing.json) no documento compacto que o console do JARVIS lê.

Uso: python3 ferramentas/console_briefing.py [saida.json] [--audio-url /_blob/ID]
Lê https://jefersonuk.github.io/jarvis-canarinho/data/briefing.json e grava o documento `briefing/hoje`.
"""
import json
import sys
import time
import urllib.request

URL = "https://jefersonuk.github.io/jarvis-canarinho/data/briefing.json?t=%d"


def compacta(d, audio_url=None):
    n = d.get("narrativa") or {}
    v = d.get("vies") or {}
    w = d.get("wdo") or {}
    loc = d.get("local") or {}
    ptax, di, win = loc.get("ptax") or {}, loc.get("di") or {}, loc.get("win") or {}
    local_txt = "; ".join(x for x in (
        ptax and "PTAX %s de %s" % (ptax.get("venda"), ptax.get("data")),
        di and "%s em %s%% (ajuste anterior %s)" % (di.get("contrato"), di.get("ultimo"), di.get("ajuste_anterior")),
        win and "%s a %s (ajuste anterior %s)" % (win.get("contrato"), win.get("ultimo"), win.get("ajuste_anterior")),
    ) if x)
    r2 = lambda x: None if x is None else round(x, 3)  # noqa: E731
    audio = d.get("audio") or {}
    return {
        "data": d.get("data"), "gerado": d.get("gerado"), "modo": d.get("modo"),
        "pregao": d.get("pregao") or d.get("data"), "pregao_extenso": d.get("pregao_extenso"),
        "vespera": bool(d.get("vespera")), "fechamento": (d.get("fechamento") or {}).get("entrada"),
        "manchete": n.get("manchete"), "roteiro": n.get("roteiro") or [],
        "leitura_global": n.get("leitura_global"), "leitura_local": n.get("leitura_local"),
        "cenarios": n.get("cenarios") or [], "atencao": d.get("atencao") or [], "cerebro": n.get("cerebro"),
        "vies": {k: v.get(k) for k in ("score", "direcao", "forca", "confianca", "gap_estimado_pct")} | {
            "fatores": [{"nome": f["nome"], "valor": f.get("valor"), "contrib": f.get("contrib")} for f in v.get("fatores") or []]},
        "wdo": {k: w.get(k) for k in ("contrato", "vencimento", "ajuste_ontem", "ajuste_status", "fechamento_ontem",
                                      "maxima_ontem", "minima_ontem", "abertura_estimada", "ultimo", "abertura",
                                      "maxima", "minima", "carimbo", "limite_alto", "limite_baixo",
                                      "fechado_hoje", "ajuste_usado_hoje")},
        "niveis": d.get("niveis") or [], "amplitude": d.get("amplitude"),
        "calib": {k: r2(v_) if isinstance(v_, float) else v_ for k, v_ in (d.get("calib") or {}).items()
                  if k not in ("serie", "desvios")},
        "placar": {k: (d.get("placar") or {}).get(k) for k in ("acertos", "n", "taxa")},
        "regime": {k: r2((d.get("regime") or {}).get(k)) if k != "tendencia" else (d.get("regime") or {}).get(k)
                   for k in ("tendencia", "vol20", "vol_percentil", "var_20d")},
        "ativos": {k: {"nome": a["nome"], "ultimo": r2(a.get("ultimo")), "desde_b3": r2(a.get("desde_b3")),
                       "var_dia": r2(a.get("var_dia"))} for k, a in (d.get("ativos") or {}).items()},
        "local_txt": local_txt,
        "agenda": [{k: e.get(k) for k in ("quando", "pais", "evento", "importancia", "consenso", "anterior", "atual", "impacto")}
                   for e in d.get("agenda") or [] if e.get("importancia") != "baixa"][:40],
        "noticias": [{k: x.get(k) for k in ("titulo", "fonte", "quando", "link", "resumo", "tags")}
                     for x in (d.get("noticias") or [])[:10]],
        "cues": audio.get("cues") or [], "voz": audio.get("voz"),
        "audio_url": audio_url, "sincronizado": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def main(argv):
    saida = argv[0] if argv and not argv[0].startswith("--") else "briefing_hoje.json"
    audio_url = argv[argv.index("--audio-url") + 1] if "--audio-url" in argv else None
    with urllib.request.urlopen(urllib.request.Request(URL % time.time(), headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        d = json.load(r)
    doc = compacta(d, audio_url)
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    a = d.get("audio") or {}
    print(json.dumps({"saida": saida, "data": doc["data"], "gerado": doc["gerado"],
                      "audio_publico": a.get("arquivo"), "bytes": len(json.dumps(doc))}))


if __name__ == "__main__":
    main(sys.argv[1:])
