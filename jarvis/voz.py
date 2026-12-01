"""Voz do JARVIS: ElevenLabs (voz escolhida na audição) com reserva no edge-tts, e efeito opcional.

Configuração em jarvis/voz.json: voice_id, modelo, efeito ("nenhum" | "leve" | "forte"), ajustes.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import time

from . import elevenlabs
from .util import AUDIO, RAIZ

CONFIG = os.path.join(RAIZ, "jarvis", "voz.json")
VOZ_RESERVA = "pt-BR-AntonioNeural"
EFEITOS = {  # leve brilho "de sistema": eco curtíssimo, coro discreto e compressão
    "leve": "highpass=f=70,aecho=0.85:0.5:9|17:0.16|0.10,chorus=0.7:0.9:45:0.18:0.25:1.8,acompressor=threshold=-18dB:ratio=3",
    "forte": "highpass=f=90,aecho=0.8:0.6:7|13|21:0.25|0.18|0.12,chorus=0.6:0.85:30|45:0.3|0.25:0.3|0.4:2|2.5,"
             "flanger=delay=1:depth=1.5:speed=0.4,acompressor=threshold=-18dB:ratio=4",
}


def config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _fala(txt):
    """Ajustes para a leitura em voz: siglas e símbolos que a voz lê mal."""
    t = txt.replace("S&P", "S and P").replace("bps", "pontos-base").replace("~", "cerca de ")
    return re.sub(r"\s+", " ", t).strip()


def aplica_efeito(caminho, efeito):
    filtro = EFEITOS.get(efeito or "")
    if not filtro or not shutil.which("ffmpeg"):
        return False
    tmp = caminho + ".fx.mp3"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", caminho, "-af", filtro,
                        "-codec:a", "libmp3lame", "-b:a", "128k", tmp], capture_output=True)
    if r.returncode == 0 and os.path.getsize(tmp) > 1000:
        os.replace(tmp, caminho)
        return True
    if os.path.exists(tmp):
        os.remove(tmp)
    return False


def _edge(texto, caminho):
    import edge_tts
    cues = []
    com = edge_tts.Communicate(texto, VOZ_RESERVA, rate="+6%", boundary="SentenceBoundary")
    with open(caminho, "wb") as f:
        for ch in com.stream_sync():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] in ("SentenceBoundary", "WordBoundary"):
                ini = ch["offset"] / 1e7
                cues.append({"ini": round(ini, 2), "fim": round(ini + ch["duration"] / 1e7, 2), "txt": ch["text"]})
    return cues


def gera(frases, nome, erros, manter=12):
    """Gera docs/audio/<nome>.mp3; devolve {arquivo, duracao, cues, voz} ou None."""
    os.makedirs(AUDIO, exist_ok=True)
    caminho = os.path.join(AUDIO, nome + ".mp3")
    falas = [_fala(f) for f in frases if f.strip()]
    cfg = config()
    voz_nome, cues = None, None
    if elevenlabs.chave() and cfg.get("voice_id"):
        try:
            mp3, cues, modelo = elevenlabs.sintetiza(falas, cfg["voice_id"], cfg.get("ajustes"), cfg.get("modelo"))
            with open(caminho, "wb") as f:
                f.write(mp3)
            if not cues:
                dur = _duracao(caminho)
                cues = elevenlabs._cues_estimadas(falas, dur) if dur else []
            voz_nome = "ElevenLabs · %s · %s" % (cfg.get("nome") or cfg["voice_id"], modelo)
        except Exception as e:  # noqa: BLE001
            erros.append("Voz ElevenLabs: %s — usando a voz reserva" % e)
            cues = None
    if voz_nome is None:
        try:
            cues = _edge(" ".join(falas), caminho)
            voz_nome = VOZ_RESERVA
        except Exception as e:  # noqa: BLE001
            erros.append("Voz: falha no edge-tts (%s); o painel usa a voz do navegador" % e)
            return None
    if aplica_efeito(caminho, cfg.get("efeito")):
        voz_nome += " · efeito " + cfg["efeito"]
    for c in cues or []:
        c["txt"] = c["txt"].replace("S and P", "S&P")
    prefixo = nome.split("-")[0]
    for velho in sorted(glob.glob(os.path.join(AUDIO, prefixo + "-*.mp3")))[:-manter]:
        os.remove(velho)
    return {"arquivo": "audio/%s.mp3?v=%d" % (nome, int(time.time())),
            "duracao": (cues[-1]["fim"] if cues else _duracao(caminho)), "cues": cues or [], "voz": voz_nome}


def _duracao(caminho):
    if not shutil.which("ffprobe"):
        return None
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", caminho],
                       capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 2)
    except ValueError:
        return None
