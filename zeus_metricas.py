"""Métricas de desempenho do Zeus: tempo de análise e tempo economizado."""
import threading

import streamlit as st

PALAVRAS_POR_MINUTO = 200   # velocidade de leitura (estimativa conservadora) para casos em texto


def formatar_duracao(segundos):
    s = int(round(max(float(segundos), 0)))
    h, resto = divmod(s, 3600)
    m, seg = divmod(resto, 60)
    if h:
        return f"{h} h {m:02d} min"
    if m:
        return f"{m} min {seg:02d} s"
    return f"{seg} s"


def estimar_tempo_manual(duracao_audio_s=None, texto=""):
    """Tempo estimado de uma análise manual (conservador).
    Áudio: ouvir tudo. Texto: ler no ritmo de PALAVRAS_POR_MINUTO."""
    if duracao_audio_s:
        return float(duracao_audio_s)
    palavras = len((texto or "").split())
    return palavras / PALAVRAS_POR_MINUTO * 60.0


def calcular_ganho(tempo_zeus_s, tempo_manual_s):
    """Devolve {'economia_s', 'percentual'} ou None se o Zeus não foi mais rápido."""
    if tempo_manual_s <= 0:
        return None
    economia = tempo_manual_s - tempo_zeus_s
    if economia <= 0:
        return None
    return {"economia_s": economia, "percentual": economia / tempo_manual_s * 100.0}


@st.cache_resource
def _repositorio():
    # Compartilhado entre todas as sessões enquanto o app estiver ligado
    return {"lock": threading.Lock(), "tempos": [], "economia_s": 0.0}


def registrar(tempo_zeus_s, tempo_manual_s):
    r = _repositorio()
    with r["lock"]:
        r["tempos"].append(float(tempo_zeus_s))
        r["economia_s"] += max(float(tempo_manual_s) - float(tempo_zeus_s), 0.0)


def resumo():
    r = _repositorio()
    with r["lock"]:
        n = len(r["tempos"])
        media = (sum(r["tempos"]) / n) if n else None
        return {"analises": n, "media_s": media, "economia_s": r["economia_s"]}