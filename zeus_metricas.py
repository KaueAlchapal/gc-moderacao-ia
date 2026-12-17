"""Métricas do Zeus: tempo ganho por caso e indicadores permanentes (Supabase).

Só números agregados são guardados (data, duração, tempos, nível, contagens).
Nenhum dado de jogador, texto, áudio ou nome é enviado ao banco.
"""
import json
import re
import threading
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests
import streamlit as st

PALAVRAS_POR_MINUTO = 200        # velocidade de leitura (estimativa conservadora) para casos em texto
FUSO = timezone(timedelta(hours=-3))   # Brasília (sem horário de verão)
TABELA = "zeus_analises"
VERSAO_APP = "2.0"
PERIODOS = ["Este mês", "Hoje", "7 dias", "Tudo"]
ROTULOS_PERIODO = {
    "Este mês": "este mês", "Hoje": "hoje", "7 dias": "últimos 7 dias", "Tudo": "desde o início",
}


# ---------------------------------------------------------------------------
# Cálculos
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Acesso ao banco (Supabase via API REST)
# ---------------------------------------------------------------------------
def _config():
    try:
        url = str(st.secrets.get("SUPABASE_URL", "")).strip().rstrip("/")
        chave = str(st.secrets.get("SUPABASE_KEY", "")).strip()
    except Exception:
        return None
    return (url, chave) if url and chave else None


def _headers(chave):
    h = {"apikey": chave, "Content-Type": "application/json"}
    if chave.startswith("eyJ"):                 # chave no formato antigo (JWT)
        h["Authorization"] = f"Bearer {chave}"
    return h


def _inserir(linha):
    cfg = _config()
    if not cfg:
        return False
    url, chave = cfg
    try:
        r = requests.post(
            f"{url}/rest/v1/{TABELA}",
            headers={**_headers(chave), "Prefer": "return=minimal"},
            data=json.dumps(linha),
            timeout=4,
        )
        return r.status_code in (200, 201, 204)
    except Exception:
        return False


def _rpc(nome, parametros):
    cfg = _config()
    if not cfg:
        return None
    url, chave = cfg
    try:
        r = requests.post(
            f"{url}/rest/v1/rpc/{nome}",
            headers=_headers(chave),
            data=json.dumps(parametros),
            timeout=6,
        )
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


@st.cache_data(ttl=60, show_spinner=False)
def _resumo_remoto(desde):
    return _rpc("zeus_resumo", {"desde": desde})


@st.cache_data(ttl=120, show_spinner=False)
def _por_dia_remoto(desde):
    return _rpc("zeus_por_dia", {"desde": desde})


@st.cache_data(ttl=120, show_spinner=False)
def _niveis_remoto(desde):
    return _rpc("zeus_niveis", {"desde": desde})


def _limpar_caches():
    _resumo_remoto.clear()
    _por_dia_remoto.clear()
    _niveis_remoto.clear()


# ---------------------------------------------------------------------------
# Reserva em memória (usada se o banco estiver indisponível)
# ---------------------------------------------------------------------------
@st.cache_resource
def _memoria():
    return {"lock": threading.Lock(), "tempos": [], "economia_s": 0.0}


# ---------------------------------------------------------------------------
# Períodos
# ---------------------------------------------------------------------------
def _inicio_periodo(periodo):
    agora = datetime.now(FUSO)
    hoje = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    if periodo == "Hoje":
        return hoje.isoformat()
    if periodo == "7 dias":
        return (hoje - timedelta(days=6)).isoformat()
    if periodo == "Este mês":
        return hoje.replace(day=1).isoformat()
    return None   # Tudo


def periodo_atual():
    return st.session_state.get("periodo_metricas", PERIODOS[0])


def seletor_periodo():
    st.selectbox("Período", PERIODOS, key="periodo_metricas", label_visibility="collapsed")


def rotulo_periodo():
    if st.session_state.get("metricas_offline"):
        return "dados temporários (banco indisponível)"
    return ROTULOS_PERIODO.get(periodo_atual(), "")


# ---------------------------------------------------------------------------
# Registro e resumo
# ---------------------------------------------------------------------------
def _extrair_dados(resposta):
    texto = resposta or ""
    nivel = None
    m = re.search(r"Recomendo \*\*(.+?)\*\*", texto)
    if m:
        nivel = m.group(1).strip().upper()[:20]
    n_frases = n_det = None
    if "\n===FRASES===\n" in texto:
        try:
            frases = json.loads(texto.split("\n===FRASES===\n", 1)[1])
            n_frases = len(frases)
            n_det = sum(1 for f in frases if f.get("d"))
        except Exception:
            pass
    return {
        "nivel": nivel,
        "n_frases": n_frases,
        "n_detectadas": n_det,
        "ia_falhou": "A IA não respondeu" in texto,
    }


def registrar(tempo_zeus_s, tempo_manual_s, tipo=None, resposta="", duracao_audio_s=None):
    """Guarda a métrica da análise. Nunca interrompe o fluxo do app."""
    try:
        mem = _memoria()
        with mem["lock"]:
            mem["tempos"].append(float(tempo_zeus_s))
            mem["economia_s"] += max(float(tempo_manual_s) - float(tempo_zeus_s), 0.0)

        d = _extrair_dados(resposta)
        linha = {
            "tipo": tipo if tipo in ("audio", "texto") else None,
            "duracao_audio_s": round(float(duracao_audio_s), 1) if duracao_audio_s else None,
            "tempo_zeus_s": round(float(tempo_zeus_s), 2),
            "tempo_manual_s": round(float(tempo_manual_s), 2),
            "nivel": d["nivel"],
            "n_frases": d["n_frases"],
            "n_detectadas": d["n_detectadas"],
            "ia_falhou": d["ia_falhou"],
            "versao": VERSAO_APP,
        }
        if _inserir(linha):
            _limpar_caches()
    except Exception:
        pass


def resumo():
    """Indicadores da equipe no período escolhido."""
    dados = _resumo_remoto(_inicio_periodo(periodo_atual())) if _config() else None
    if isinstance(dados, dict):
        st.session_state["metricas_offline"] = False
        return {
            "analises": int(dados.get("analises") or 0),
            "media_s": dados.get("media_s"),
            "economia_s": float(dados.get("economia_s") or 0.0),
        }
    # Reserva: banco indisponível ou não configurado
    st.session_state["metricas_offline"] = True
    mem = _memoria()
    with mem["lock"]:
        n = len(mem["tempos"])
        media = (sum(mem["tempos"]) / n) if n else None
        return {"analises": n, "media_s": media, "economia_s": mem["economia_s"]}


# ---------------------------------------------------------------------------
# Painel de impacto (para apresentar à gestão)
# ---------------------------------------------------------------------------
def painel_impacto():
    with st.expander(":material/monitoring: Impacto do Zeus (métricas da equipe)"):
        if not _config():
            st.info("O banco de métricas ainda não está configurado (SUPABASE_URL e SUPABASE_KEY nos Secrets).")
            return

        periodo = st.radio("Período", PERIODOS, horizontal=True, key="periodo_impacto")
        desde = _inicio_periodo(periodo)
        dados = _resumo_remoto(desde)
        if not isinstance(dados, dict):
            st.warning("Não foi possível ler o banco de métricas agora. Tente novamente em instantes.")
            return

        n = int(dados.get("analises") or 0)
        if n == 0:
            st.caption("Ainda não há análises neste período.")
            return

        economia = float(dados.get("economia_s") or 0.0)
        manual = float(dados.get("manual_s") or 0.0)
        media = dados.get("media_s")
        otimizacao = (economia / manual * 100.0) if manual > 0 else 0.0

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Análises", n)
        c2.metric("Tempo economizado", formatar_duracao(economia))
        c3.metric("Otimização", f"{otimizacao:.0f}%")
        c4.metric("Tempo médio do Zeus", formatar_duracao(media) if media is not None else "—")

        por_dia = _por_dia_remoto(desde)
        if isinstance(por_dia, list) and por_dia:
            df = pd.DataFrame(por_dia)
            df["dia"] = pd.to_datetime(df["dia"])
            df["horas economizadas"] = df["economia_s"].astype(float) / 3600.0
            st.caption("Horas economizadas por dia")
            st.bar_chart(df.set_index("dia")["horas economizadas"], height=200)

        niveis = _niveis_remoto(desde)
        if isinstance(niveis, list) and niveis:
            dn = pd.DataFrame(niveis)
            st.caption("Análises por nível recomendado")
            st.bar_chart(dn.set_index("nivel")["analises"], height=200)

        st.caption(
            "Tempo economizado = tempo manual estimado menos o tempo do Zeus. "
            "Áudio: duração do arquivo (ouvir por inteiro). Texto: leitura a 200 palavras por minuto. "
            "Somente números agregados são armazenados."
        )