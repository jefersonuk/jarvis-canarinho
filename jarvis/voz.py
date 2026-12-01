"""Voz do JARVIS: áudio neural pt-BR (edge-tts) com tempos por frase para legendas."""
import glob
import os
import re
import time

from .util import AUDIO

VOZ = "pt-BR-AntonioNeural"
VELOCIDADE = "+6%"


def _fala(txt):
    """Ajustes para a leitura em voz: siglas e símbolos que a voz lê mal."""
    t = txt.replace("S&P", "S and P").replace("bps", "pontos-base").replace("~", "cerca de ")
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def gera(frases, nome, erros, manter=12):
    """Gera docs/audio/<nome>.mp3; devolve {arquivo, duracao, cues[{ini,fim,txt}], voz} ou None."""
    try:
        import edge_tts
    except ImportError:
        erros.append("Voz: edge-tts não instalado (o painel usa a voz do navegador)")
        return None
    texto = " ".join(_fala(f) for f in frases if f.strip())
    os.makedirs(AUDIO, exist_ok=True)
    caminho = os.path.join(AUDIO, nome + ".mp3")
    cues = []
    try:
        com = edge_tts.Communicate(texto, VOZ, rate=VELOCIDADE, boundary="SentenceBoundary")
        with open(caminho + ".tmp", "wb") as f:
            for ch in com.stream_sync():
                if ch["type"] == "audio":
                    f.write(ch["data"])
                elif ch["type"] in ("SentenceBoundary", "WordBoundary"):
                    ini = ch["offset"] / 1e7
                    txt = ch["text"].replace("S and P", "S&P")
                    cues.append({"ini": round(ini, 2), "fim": round(ini + ch["duration"] / 1e7, 2), "txt": txt})
        os.replace(caminho + ".tmp", caminho)
    except Exception as e:  # noqa: BLE001
        erros.append("Voz: falha no edge-tts (%s); o painel usa a voz do navegador" % e)
        return None
    # mantém só os áudios mais recentes de cada tipo
    prefixo = nome.split("-")[0]
    for velho in sorted(glob.glob(os.path.join(AUDIO, prefixo + "-*.mp3")))[:-manter]:
        os.remove(velho)
    return {"arquivo": "audio/%s.mp3?v=%d" % (nome, int(time.time())), "duracao": cues[-1]["fim"] if cues else None,
            "cues": cues, "voz": VOZ}
