"""Voz do JARVIS no ElevenLabs: síntese com tempos (legendas), audição e criação de voz original.

A chave vem de ELEVENLABS_API_KEY (segredo do GitHub); nada aqui a imprime.
"""
import base64
import json
import os
import urllib.error
import urllib.request

API = "https://api.elevenlabs.io"
# do melhor para o mais compatível; se um falhar, tenta o seguinte
MODELOS = ["eleven_v4", "eleven_multilingual_v2", "eleven_flash_v2_5"]
SEM_IDIOMA = {"eleven_multilingual_v2"}  # este modelo não aceita language_code


def chave():
    return os.environ.get("ELEVENLABS_API_KEY", "").strip()


def _req(metodo, rota, corpo=None, timeout=120, accept="application/json"):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(API + rota, data=dados, method=metodo, headers={
        "xi-api-key": chave(), "Content-Type": "application/json", "Accept": accept,
        "User-Agent": "jarvis-canarinho"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        corpo_erro = e.read()[:300].decode("utf-8", "replace")
        raise RuntimeError("ElevenLabs HTTP %s em %s: %s" % (e.code, rota.split("?")[0], corpo_erro))


def _cues(alinhamento, texto_original):
    """Frases com início e fim, a partir do tempo de cada caractere."""
    chars = alinhamento.get("characters") or []
    ini = alinhamento.get("character_start_times_seconds") or []
    fim = alinhamento.get("character_end_times_seconds") or []
    cues, buf, t0 = [], "", None
    for i, ch in enumerate(chars):
        if t0 is None and ch.strip():
            t0 = ini[i]
        buf += ch
        if ch in ".!?" and (i + 1 == len(chars) or chars[i + 1] in " \n"):
            if buf.strip():
                cues.append({"ini": round(t0 or 0, 2), "fim": round(fim[i], 2), "txt": buf.strip()})
            buf, t0 = "", None
    if buf.strip() and t0 is not None:
        cues.append({"ini": round(t0, 2), "fim": round(fim[-1], 2), "txt": buf.strip()})
    return cues


def _cues_estimadas(frases, duracao):
    total = sum(len(f) for f in frases) or 1
    t, out = 0.0, []
    for f in frases:
        d = duracao * len(f) / total
        out.append({"ini": round(t, 2), "fim": round(t + d, 2), "txt": f})
        t += d
    return out


def sintetiza(frases, voice_id, ajustes=None, modelo=None):
    """Devolve (mp3_bytes, cues, modelo_usado). Tenta com tempos; senão, áudio simples."""
    texto = " ".join(f.strip() for f in frases if f.strip())
    vs = {"stability": 0.42, "similarity_boost": 0.8, "style": 0.38, "use_speaker_boost": True, "speed": 1.03}
    vs.update(ajustes or {})
    erros = []
    for m in ([modelo] if modelo else []) + [x for x in MODELOS if x != modelo]:
        corpo = {"text": texto, "model_id": m, "voice_settings": vs}
        if m not in SEM_IDIOMA:
            corpo["language_code"] = "pt"
        try:
            r = json.loads(_req("POST", "/v1/text-to-speech/%s/with-timestamps?output_format=mp3_44100_128" % voice_id, corpo))
            mp3 = base64.b64decode(r["audio_base64"])
            cues = _cues(r.get("alignment") or r.get("normalized_alignment") or {}, texto)
            return mp3, cues, m
        except Exception as e:  # noqa: BLE001
            erros.append("%s: %s" % (m, e))
            try:  # sem tempos: áudio simples e legendas estimadas
                mp3 = _req("POST", "/v1/text-to-speech/%s?output_format=mp3_44100_128" % voice_id, corpo,
                           accept="audio/mpeg")
                return mp3, None, m
            except Exception as e2:  # noqa: BLE001
                erros.append("%s (simples): %s" % (m, e2))
    raise RuntimeError(" | ".join(erros)[:900])


def apaga_voz(voice_id, manter):
    """Apaga uma voz da conta, só se o nome começar com "JARVIS" e não for a voz escolhida."""
    if not voice_id or voice_id == manter:
        return "mantida"
    info = json.loads(_req("GET", "/v1/voices/%s" % voice_id))
    nome = info.get("name") or ""
    if not nome.startswith("JARVIS"):
        return "ignorada (nome %r não é das candidatas)" % nome
    _req("DELETE", "/v1/voices/%s" % voice_id)
    return "apagada (%s)" % nome


# ------------------------------------------------------------------ audição
DESCRICOES = [
    ("A", "Voz masculina madura de assistente de inteligência artificial, refinada, calma e precisa, com "
          "elegância de mordomo britânico, timbre médio-grave e um leve brilho metálico. Fala português do Brasil "
          "com dicção impecável e um entusiasmo contido."),
    ("B", "Voz masculina de inteligência artificial sofisticada, tom de barítono suave, articulação perfeita, "
          "ritmo confiante e levemente bem-humorado, como um assistente de alta tecnologia de um laboratório de "
          "engenharia. Português do Brasil, sem sotaque regional."),
    ("C", "Voz masculina sintética e elegante, de computador de bordo amigável, clara e serena, ligeiramente "
          "robótica nas consoantes, com calor humano na entonação. Português do Brasil."),
]
TEXTO_AMOSTRA = ("Bom dia, Jeferson! Que excelente dia para operar. Todos os sistemas estão online: "
                 "o DXY sobe três décimos, os emergentes recuam e o mini dólar abre perto de cinco mil, "
                 "seiscentos e vinte pontos. Na agenda, payroll às dez e meia. Estou pronto quando o senhor estiver.")


def busca_biblioteca(n=3):
    """Vozes públicas no estilo assistente refinado (não clones de pessoas reais)."""
    vistos, out = set(), []
    for termo in ("AI assistant butler", "sophisticated AI", "british butler", "refined narrator"):
        try:
            r = json.loads(_req("GET", "/v1/shared-voices?page_size=20&gender=male&search=%s"
                                % urllib.request.quote(termo)))
        except Exception:  # noqa: BLE001
            continue
        for v in r.get("voices") or []:
            nome = (v.get("name") or "")
            desc = (v.get("description") or "").lower()
            # fora: vozes que dizem imitar ator, celebridade ou personagem de filme
            if any(p in (nome.lower() + " " + desc) for p in ("bettany", "jarvis", "iron man", "celebrity",
                                                             "impression", "parody", "famous")):
                continue
            if v.get("voice_id") in vistos:
                continue
            vistos.add(v.get("voice_id"))
            out.append(v)
    out.sort(key=lambda v: -(v.get("usage_character_count_1y") or v.get("cloned_by_count") or 0))
    return out[:n]


def audicao(pasta, erros):
    """Cria 3 vozes originais (Voice Design) + até 3 da biblioteca e grava amostras em pasta."""
    os.makedirs(pasta, exist_ok=True)
    cands = []
    for letra, desc in DESCRICOES:
        try:
            r = json.loads(_req("POST", "/v1/text-to-voice/design?output_format=mp3_44100_128", {
                "voice_description": desc, "text": TEXTO_AMOSTRA, "model_id": "eleven_multilingual_ttv_v2"}, timeout=180))
            p = (r.get("previews") or [])[0]
            salvo = json.loads(_req("POST", "/v1/text-to-voice", {
                "voice_name": "JARVIS Canarinho %s" % letra, "voice_description": desc[:500],
                "generated_voice_id": p["generated_voice_id"]}))
            arq = "original-%s.mp3" % letra
            with open(os.path.join(pasta, arq), "wb") as f:
                f.write(base64.b64decode(p["audio_base_64"]))
            cands.append({"id": "original-" + letra, "nome": "JARVIS Canarinho %s (voz original)" % letra,
                          "voice_id": salvo["voice_id"], "arquivo": arq, "descricao": desc, "origem": "Voice Design"})
        except Exception as e:  # noqa: BLE001
            erros.append("Voz original %s: %s" % (letra, e))
    for i, v in enumerate(busca_biblioteca()):
        try:
            novo = json.loads(_req("POST", "/v1/voices/add/%s/%s" % (v["public_owner_id"], v["voice_id"]),
                                   {"new_name": "JARVIS bib %d" % (i + 1)}))
            vid = novo.get("voice_id") or v["voice_id"]
            mp3, _, m = sintetiza([TEXTO_AMOSTRA], vid)
            arq = "biblioteca-%d.mp3" % (i + 1)
            with open(os.path.join(pasta, arq), "wb") as f:
                f.write(mp3)
            cands.append({"id": "biblioteca-%d" % (i + 1), "nome": v.get("name"), "voice_id": vid, "arquivo": arq,
                          "descricao": (v.get("description") or "")[:300], "origem": "Biblioteca ElevenLabs",
                          "sotaque": v.get("accent"), "modelo": m})
        except Exception as e:  # noqa: BLE001
            erros.append("Biblioteca %s: %s" % (v.get("name"), e))
    return cands
