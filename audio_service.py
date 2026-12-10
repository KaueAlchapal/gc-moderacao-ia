import io
import os
import re
import tempfile
import time

import numpy as np
from pydub import AudioSegment
from pydub.effects import normalize

MODELO_WHISPER = "whisper-large-v3"
CHUNK_ALVO_MS = 90 * 1000       # ~1,5 min por pedaço (o Whisper perde menos trechos em áudios curtos)
JANELA_BUSCA_MS = 10_000        # procura um ponto de baixo volume antes do corte
PASSO_MS = 250
PAD_FALA_MS = 400               # folga ao redor de cada trecho de voz
GAP_ENTRE_FALAS_MS = 300        # silêncio curto colocado entre trechos de voz

PROMPT_WHISPER = (
    "Beleza, pessoal. Podem vir, estamos prontos! Porra, caralho, que merda. "
    "Dropa aí, tá chitado, amarelo, roxo, azul, smoke, flash, molotov, eco."
)
# Frases que o Whisper costuma "inventar" em ruído/silêncio
ALUCINACOES = re.compile(
    r"(transcri\w*\s+literal|sem\s+censura|gracias\s+por\s+ver|obrigad[oa]\s+por\s+(assistir|ver)|"
    r"legendas?\s+pel[oa]|inscreva-se|subscribe|thanks\s+for\s+watching|amara\.org|"
    r"podem\s+vir,?\s+estamos\s+prontos|bora\s+jogar,?\s+vamos\s+l[aá]|"
    r"dropa\s+a[ií],?\s+t[aá]\s+chitado)",
    re.IGNORECASE,
)

# Trechos com estes termos NUNCA são descartados (para moderação, não perder ofensa é prioridade)
TERMOS_PRESERVAR = re.compile(
    r"(macac|mangac|mono|negr|pret[oa]|viad|veado|puta|fdp|vtnc|arromb|retard|estupr|estrup|"
    r"favel|pobre|gord[oa]|chimpanz|gorila|neandertal|primata|nazi|hitler|nigg|monkey|"
    r"merda|bosta|caralho|porra|mata|matar|idiota|lixo|animal|burro)",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Volume: sobe falas baixas em relação às altas (sem amplificar o ruído de fundo)
# ---------------------------------------------------------------------------
def _nivelar_volume(audio):
    try:
        amostras = np.array(audio.get_array_of_samples(), dtype=np.float32)
        sr = audio.frame_rate
        janela = max(1, int(sr * 0.25))
        n = amostras.size // janela
        if n < 4:
            return audio
        blocos = amostras[: n * janela].reshape(n, janela)
        rms = np.sqrt(np.mean(blocos ** 2, axis=1)) + 1e-9
        nivel = 20 * np.log10(rms / 32768.0)
        piso = np.percentile(nivel, 10)
        alvo = np.percentile(nivel, 90) - 4.0
        ganho_db = np.clip(alvo - nivel, 0.0, 18.0)
        ganho_db = np.where(nivel < piso + 8.0, 0.0, ganho_db)   # ruído de fundo não é amplificado
        ganho_db = np.pad(ganho_db, 1, mode="edge")
        ganho_db = np.convolve(ganho_db, np.ones(3) / 3, mode="valid")
        centros = (np.arange(n) + 0.5) * janela
        ganho_lin = (10 ** (ganho_db / 20.0)).astype(np.float32)
        ganho = np.interp(np.arange(amostras.size), centros, ganho_lin).astype(np.float32)
        saida = np.clip(amostras * ganho, -32768, 32767).astype(np.int16)
        return AudioSegment(data=saida.tobytes(), sample_width=2, frame_rate=sr, channels=1)
    except Exception:
        return audio  # em caso de qualquer problema, segue com o áudio original


# ---------------------------------------------------------------------------
# Detecção de voz (VAD simples, relativo ao ruído de fundo de cada arquivo)
# ---------------------------------------------------------------------------
def _db_janelas(audio, janela_ms=100):
    valores = []
    for i in range(0, len(audio), janela_ms):
        db = audio[i:i + janela_ms].dBFS
        valores.append(-90.0 if db == float("-inf") else db)
    return valores


def _somente_voz(audio):
    """Mantém apenas os trechos com voz. Se nada for detectado, devolve o áudio original."""
    from pydub.silence import detect_nonsilent

    dbs = sorted(_db_janelas(audio))
    if not dbs:
        return audio
    piso = dbs[int(len(dbs) * 0.10)]                     # ruído de fundo (percentil 10)
    limiar = min(piso + 12, audio.dBFS - 6)

    trechos = detect_nonsilent(audio, min_silence_len=600, silence_thresh=limiar, seek_step=50)
    if not trechos:
        return audio

    # Aplica a folga e junta trechos que se sobrepõem (evita enviar o mesmo áudio duas vezes)
    juntos = []
    for ini, fim in trechos:
        ini = max(ini - PAD_FALA_MS, 0)
        fim = min(fim + PAD_FALA_MS, len(audio))
        if juntos and ini <= juntos[-1][1]:
            juntos[-1][1] = max(juntos[-1][1], fim)
        else:
            juntos.append([ini, fim])

    resultado = AudioSegment.empty()
    gap = AudioSegment.silent(duration=GAP_ENTRE_FALAS_MS, frame_rate=audio.frame_rate)
    for ini, fim in juntos:
        resultado += audio[ini:fim] + gap
    return resultado if len(resultado) > 1000 else audio


# ---------------------------------------------------------------------------
# Divisão em pedaços (cortando em pontos de baixo volume)
# ---------------------------------------------------------------------------
def _achar_corte(audio, alvo_ms):
    inicio = max(alvo_ms - JANELA_BUSCA_MS, 0)
    melhor_t, melhor_db = alvo_ms, float("inf")
    for t in range(inicio, alvo_ms, PASSO_MS):
        db = audio[t:t + 300].dBFS
        if db < melhor_db:
            melhor_db, melhor_t = db, t
    return melhor_t


def _dividir(audio):
    pedacos, pos, total = [], 0, len(audio)
    while pos < total:
        if total - pos <= CHUNK_ALVO_MS + JANELA_BUSCA_MS:
            pedacos.append(audio[pos:])
            break
        corte = _achar_corte(audio, pos + CHUNK_ALVO_MS)
        pedacos.append(audio[pos:corte])
        pos = corte
    return pedacos


# ---------------------------------------------------------------------------
# Transcrição
# ---------------------------------------------------------------------------
def _g(obj, chave, padrao=None):
    if isinstance(obj, dict):
        return obj.get(chave, padrao)
    return getattr(obj, chave, padrao)


def _obter_segmentos(resp):
    segs = _g(resp, "segments")
    if segs is None:
        extra = getattr(resp, "model_extra", None) or {}
        segs = extra.get("segments")
    return segs


def _avaliar_segmento(seg):
    """Devolve (manter?, motivo, texto). Só descarta com bastante certeza."""
    texto = (_g(seg, "text", "") or "").strip()
    if not texto:
        return False, "vazio", texto
    if ALUCINACOES.search(texto):
        return False, "frase típica de alucinação do Whisper", texto
    if TERMOS_PRESERVAR.search(texto):
        return True, "", texto            # termo sensível: nunca descarta
    no_speech = _g(seg, "no_speech_prob", 0.0) or 0.0
    logprob = _g(seg, "avg_logprob", 0.0) or 0.0
    compressao = _g(seg, "compression_ratio", 0.0) or 0.0
    if no_speech > 0.8 and logprob < -1.2:
        return False, "provável ruído, sem fala", texto
    if compressao > 2.8 and logprob < -1.0:
        return False, "provável loop de repetição", texto
    return True, "", texto


def _transcrever_pedaco(groq_client, pedaco, descartados):
    buffer = io.BytesIO()
    pedaco.export(buffer, format="wav")
    dados = buffer.getvalue()

    ultimo_erro = None
    for tentativa in range(3):
        try:
            resp = groq_client.audio.transcriptions.create(
                file=("audio.wav", dados),
                model=MODELO_WHISPER,
                prompt=PROMPT_WHISPER,
                response_format="verbose_json",
                temperature=0.0,
            )
            segs = _obter_segmentos(resp)
            if segs:
                linhas = []
                for s in segs:
                    manter, motivo, texto = _avaliar_segmento(s)
                    if manter:
                        linhas.append(texto)
                    elif texto:
                        descartados.append(f"{texto}  ·  motivo: {motivo}")
                return linhas
            texto = (_g(resp, "text", "") or "").strip()
            frases = re.split(r"(?<=[.!?…])\s+", texto)
            linhas = []
            for f in frases:
                f = f.strip()
                if not f:
                    continue
                if ALUCINACOES.search(f):
                    descartados.append(f"{f}  ·  motivo: frase típica de alucinação do Whisper")
                else:
                    linhas.append(f)
            return linhas
        except Exception as e:
            ultimo_erro = e
            time.sleep(3 * (tentativa + 1))
    raise RuntimeError(f"Falha na transcrição após 3 tentativas: {ultimo_erro}")


def _colapsar_loops(linhas, descartados):
    """Remove loops de alucinação (mesma frase 4+ vezes seguidas), exceto termos sensíveis."""
    saida, anterior, repeticoes = [], None, 0
    for l in linhas:
        chave = re.sub(r"\W+", " ", l.lower()).strip()
        if chave == anterior:
            repeticoes += 1
        else:
            anterior, repeticoes = chave, 1
        if repeticoes > 3 and not TERMOS_PRESERVAR.search(chave):
            descartados.append(f"{l}  ·  motivo: repetição em sequência")
            continue
        saida.append(l)
    return saida

# Correções de termos de CS2 que o Whisper costuma escrever errado (amplie à vontade)
CORRECOES_CS2 = [
    (r"\bdr[oó]p+a\s+ap\b", "dropa aí"),
    (r"\bdr[oó]p+a\b", "dropa"),
    (r"\bdr[oó]p+ar\b", "dropar"),
    (r"\bchitad([oa]s?)\b", r"cheatad\1"),
]


def _corrigir_cs2(texto):
    for padrao, novo in CORRECOES_CS2:
        def _trocar(m, novo=novo):
            r = m.expand(novo)
            return r[:1].upper() + r[1:] if m.group(0)[:1].isupper() else r
        texto = re.sub(padrao, _trocar, texto, flags=re.IGNORECASE)
    return texto

def transcrever_audio(groq_client, arquivo_audio, descartados=None, info=None):
    """Devolve a transcrição (um segmento por linha). Se uma lista for passada em 'descartados',
    ela recebe os trechos que o filtro removeu, para conferência."""
    if descartados is None:
        descartados = []

    sufixo = os.path.splitext(arquivo_audio.name)[1] or ".wav"
    with tempfile.NamedTemporaryFile(delete=False, suffix=sufixo) as tmp:
        tmp.write(arquivo_audio.getvalue())
        caminho = tmp.name

    try:
        audio = AudioSegment.from_file(caminho)
        if info is not None:
            info["duracao_s"] = len(audio) / 1000.0
        audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)  # 16 kHz, mono, 16 bits
        if audio.dBFS == float("-inf"):
            return ""
        audio = normalize(audio, headroom=1.0)   # sobe o volume geral
        audio = _nivelar_volume(audio)           # sobe falas baixas em relação às altas
        audio = _somente_voz(audio)              # descarta ruído de fundo (onde o Whisper alucina)

        linhas = []
        for pedaco in _dividir(audio):
            linhas.extend(_transcrever_pedaco(groq_client, pedaco, descartados))
        return "\n".join(_corrigir_cs2(l) for l in _colapsar_loops(linhas, descartados))
    finally:
        if os.path.exists(caminho):
            os.remove(caminho)