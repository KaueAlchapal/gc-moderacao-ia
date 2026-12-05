import streamlit as st
import os
import re
import html
import json
from groq import Groq

import auth
import data_manager
import ai_service
import audio_service

# ---------------------------------------------------------------------------
# Ajustes rápidos de tamanho (edite aqui)
# ---------------------------------------------------------------------------
ESCALA_UI = 13.5     # fonte base em px (padrão do Streamlit = 16). Menor = tudo mais compacto.
ALTURA_LISTA = 400   # altura (px) da lista de frases com caixinhas

st.set_page_config(page_title="Zeus AI - Moderação", page_icon="⚡", layout="wide")

CSS = """
<style>
/* Escala geral (equivale a diminuir o zoom do navegador) */
html { font-size: __ESCALA__px !important; }

/* Área principal: menos margem, mais espaço útil */
div.block-container, [data-testid="stMainBlockContainer"] {
    padding: 3.2rem 1.6rem 1.5rem 1.6rem !important;
    max-width: 100% !important;
}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] { gap: 0.65rem !important; }
[data-testid="stMainBlockContainer"] h1 { font-size: 1.75rem !important; line-height: 1.2 !important; padding: 0 0 0.1rem 0 !important; }
[data-testid="stMainBlockContainer"] h3 { font-size: 1.15rem !important; padding: 0.1rem 0 0.3rem 0 !important; }

/* Barra lateral mais compacta */
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.6rem !important; }

/* Botões e campos */
div.stButton > button[kind="primary"] { background-color: #00AEEF !important; color: white !important; border: none !important; font-weight: bold !important; }
div.stButton > button[kind="primary"]:hover { background-color: #008CBA !important; }
div[data-testid="stForm"] { border-color: #333333; padding: 0.8rem !important; }
div[data-testid="stTextArea"] textarea { font-size: 1rem !important; line-height: 1.4 !important; }

/* Lista de frases: compacta e legível */
.st-key-lista_frases, .st-key-lista_frases [data-testid="stVerticalBlock"] { gap: 0.1rem !important; }
div[data-testid="stCheckbox"] { min-height: 0 !important; }
div[data-testid="stCheckbox"] p { font-size: 1rem !important; line-height: 1.35 !important; }

/* Bloco da Toxicidade Extraída (texto corrido, com botão de copiar nativo) */
div[data-testid="stCode"] pre, div[data-testid="stCode"] code {
    font-family: "Source Sans Pro", sans-serif !important;
    font-size: 1rem !important;
    white-space: pre-wrap !important;
    word-break: break-word !important;
}
</style>
"""
st.markdown(CSS.replace("__ESCALA__", str(ESCALA_UI)), unsafe_allow_html=True)

auth.inicializar_autenticacao()
auth.verificar_acesso()

if 'analise_concluida' not in st.session_state:
    st.session_state.analise_concluida = False
    st.session_state.ultimo_texto = ""
    st.session_state.ultima_recomendacao = ""
    st.session_state.arquivo_audio_atual = None
    st.session_state.uploader_key = 0

def resetar_app():
    st.session_state.analise_concluida = False
    st.session_state.ultimo_texto = ""
    st.session_state.ultima_recomendacao = ""
    st.session_state.arquivo_audio_atual = None
    st.session_state.uploader_key += 1
    st.session_state.analise_id = st.session_state.get("analise_id", 0) + 1

# ---------------------------------------------------------------------------
# Seleção de frases (Toxicidade Extraída)
# ---------------------------------------------------------------------------
def _md(texto):
    """Escapa caracteres do markdown para a frase aparecer exatamente como foi dita."""
    return re.sub(r'([\\`*_\[\]()#~$:<>|])', r'\\\1', texto)

def _alternar_frase(i, chave):
    if st.session_state.get(chave):
        st.session_state.sel_ids.add(i)
    else:
        st.session_state.sel_ids.discard(i)

def _restaurar_selecao():
    st.session_state.sel_ids = set(st.session_state.sel_inicial)
    st.session_state.sel_ver = st.session_state.get("sel_ver", 0) + 1

def _mostrar_codigo(texto):
    try:
        st.code(texto, language=None, wrap_lines=True)
    except TypeError:
        st.code(texto, language=None)

df_casos = data_manager.carregar_csv()

chave_groq_audio = st.secrets.get("GROQ_API_KEY_AUDIO")
chave_groq_texto = st.secrets.get("GROQ_API_KEY_TEXT")

if not chave_groq_audio or not chave_groq_texto:
    st.error("⚠️ Chaves da Groq não encontradas! Configure GROQ_API_KEY_AUDIO e GROQ_API_KEY_TEXT nos Secrets.")
    st.stop()

groq_client_audio = Groq(api_key=chave_groq_audio)
groq_client_texto = Groq(api_key=chave_groq_texto)

with st.sidebar:
    col_logo1, col_logo2, col_logo3 = st.columns([1.5, 1, 1.5])
    with col_logo2:
        if os.path.exists("logo.png"):
            st.image("logo.png", use_container_width=True)

    st.markdown("<h3 style='text-align: center; margin-top: -15px;' anchor=False>Zeus Control</h3>", unsafe_allow_html=True)

    if st.session_state.is_admin:
        st.markdown(f"<p style='text-align: center; color: #4CAF50; font-size: 0.9rem; margin-top: -10px;'>✅ Corporativo · {len(df_casos)} casos</p>", unsafe_allow_html=True)
    else:
        st.warning(f"👀 Convidado: {st.session_state.guest_uses}/2 usos")

    st.divider()

    if st.button("🔄 Nova Análise", type="primary", use_container_width=True):
        resetar_app()
        st.rerun()

    if st.session_state.is_admin and st.session_state.analise_concluida and st.session_state.ultimo_texto:
        st.divider()
        st.markdown("### 🧠 Treinar IA (ML)")
        st.caption("Punição real aplicada:")

        punicao_real = st.selectbox(
            "Veredito:",
            ["SEM PUNIÇÃO", "Alerta", "Cartão 1", "Cartão 2", "Cartão 3", "Cartão 4", "Cartão 5", "BAN"],
            label_visibility="collapsed"
        )

        if st.button("💾 Salvar", use_container_width=True):
            data_manager.salvar_feedback(st.session_state.ultimo_texto, punicao_real)
            st.toast("✅ Caso salvo com sucesso na base de ML!", icon="🚀")

col_entrada, col_saida = st.columns([1, 1.3], gap="medium")

with col_entrada:
    st.title("Zeus - IA Moderadora de CX", anchor=False)
    st.caption("Ferramenta de análise avançada de toxicidade e infrações.")

    concluida = st.session_state.analise_concluida

    # Depois da análise, o formulário recolhe e a Toxicidade Extraída sobe para o topo
    with st.expander("📥 Dados do caso" + (" (clique para editar)" if concluida else ""), expanded=not concluida):
        aba_texto, aba_audio = st.tabs(["📝 Analisar Chat/Log", "🎧 Transcrever Áudio"])

        with aba_texto:
            with st.form("form_texto", clear_on_submit=False):
                texto_report = st.text_area("📋 Cole o report recebido:", height=110)

                c1, c2 = st.columns(2)
                with c1:
                    status_assinante_texto = st.toggle("⭐ Assinante?", key="ass_t")
                with c2:
                    tipo_partida_texto = st.selectbox(
                        "🎮 Partida (Antijogo):",
                        ["Não se aplica", "Ranked", "Lobby / GC Solo"], key="part_t"
                    )
                submit_texto = st.form_submit_button("🔍 Executar Análise", use_container_width=True)

        with aba_audio:
            with st.form("form_audio", clear_on_submit=False):
                arquivo_audio = st.file_uploader("🎧 Selecione o áudio (.wav, .mp3)", type=["wav", "mp3", "m4a", "ogg"], key=f"audio_uploader_{st.session_state.uploader_key}")

                chat_complementar = st.text_area(
                    "💬 Chat/log complementar do mesmo jogador (opcional):",
                    height=68,
                    key=f"chat_comp_{st.session_state.uploader_key}",
                    help="Se o jogador também ofendeu no chat, cole aqui. O Zeus analisa áudio e chat juntos."
                )

                c3, c4 = st.columns(2)
                with c3:
                    status_assinante_audio = st.toggle("⭐ Assinante?", key="ass_a")
                with c4:
                    tipo_partida_audio = st.selectbox(
                        "🎮 Partida (Antijogo):",
                        ["Não se aplica", "Ranked", "Lobby / GC Solo"], key="part_a"
                    )
                submit_audio = st.form_submit_button("🎧 Transcrever e Julgar", use_container_width=True)

    # ----- Processamento (fora do expander, para o indicador sempre ficar visível) -----
    if submit_texto:
        if auth.bloqueio_limite_convidado():
            pass
        elif not texto_report.strip():
            st.toast("⚠️ Cole algum texto antes de analisar.", icon="⚠️")
        else:
            with st.spinner("⚡ Zeus está analisando..."):
                try:
                    texto_resposta = ai_service.analisar_com_groq(
                        groq_client_texto, df_casos, texto_report, status_assinante_texto, tipo_partida_texto
                    )

                    st.session_state.ultimo_texto = texto_report
                    st.session_state.ultima_recomendacao = texto_resposta
                    st.session_state.arquivo_audio_atual = None
                    st.session_state.analise_id = st.session_state.get("analise_id", 0) + 1
                    st.session_state.analise_concluida = True
                    auth.registrar_uso_convidado()
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro ao analisar texto: {e}")

    if submit_audio:
        if auth.bloqueio_limite_convidado():
            pass
        elif arquivo_audio is None:
            st.toast("⚠️ Faça o upload de um áudio.", icon="⚠️")
        else:
            try:
                with st.spinner("1/2 ⚡ Transcrevendo áudio em alta velocidade..."):
                    texto_transcrito = audio_service.transcrever_audio(groq_client_audio, arquivo_audio)

                texto_completo = texto_transcrito.strip()
                if chat_complementar.strip():
                    texto_completo = (texto_completo + "\n" + chat_complementar.strip()).strip()

                with st.spinner("2/2 🧠 Aplicando regras corporativas..."):
                    if not texto_completo:
                        st.session_state.ultimo_texto = ""
                        st.session_state.ultima_recomendacao = "⚠️ A transcrição falhou ou não identificou voz inteligível no áudio."
                    else:
                        texto_recomendacao = ai_service.analisar_com_groq(
                            groq_client_texto, df_casos, texto_completo, status_assinante_audio, tipo_partida_audio
                        )

                        st.session_state.ultimo_texto = texto_completo
                        st.session_state.ultima_recomendacao = texto_recomendacao

                    st.session_state.arquivo_audio_atual = arquivo_audio
                    st.session_state.analise_id = st.session_state.get("analise_id", 0) + 1
                    st.session_state.analise_concluida = True
                    auth.registrar_uso_convidado()
                    st.rerun()

            except Exception as e:
                st.error(f"Erro fatal ao processar áudio: {e}")

    # ----- Leitura do resultado guardado -----
    toxicidade_extraida = ""
    detalhes_md = ""
    frases = []
    recomendacao_bruta = st.session_state.ultima_recomendacao if st.session_state.ultima_recomendacao else ""

    if "\n===FRASES===\n" in recomendacao_bruta:
        recomendacao_bruta, frases_json = recomendacao_bruta.split("\n===FRASES===\n", 1)
        try:
            frases = json.loads(frases_json)
        except Exception:
            frases = []

    if "===DETALHES===" in recomendacao_bruta:
        recomendacao_bruta, detalhes_md = recomendacao_bruta.split("===DETALHES===", 1)
        detalhes_md = detalhes_md.strip()

    veredito_final = recomendacao_bruta.strip()

    if not veredito_final and st.session_state.analise_concluida:
        veredito_final = "⚠️ O modelo falhou a gerar o laudo ou retornou um valor nulo. Tente executar a análise novamente."
    elif re.search(r"(^|\n)\s*---\s*(\n|$)", veredito_final):
        partes = re.split(r"\n?\s*---\s*\n?", veredito_final, maxsplit=1)
        linha_tox = re.sub(r"^\s*TOXICIDADE(\s+EXTRA[ÍI]DA)?\s*:\s*", "", partes[0], flags=re.IGNORECASE).strip()
        veredito_final = partes[1].strip() if len(partes) > 1 else veredito_final

        if linha_tox and "NENHUMA" not in linha_tox.upper():
            toxicidade_extraida = linha_tox

    # Seleção inicial = frases que o Zeus detectou (refeita a cada nova análise)
    if frases and st.session_state.get("sel_para") != st.session_state.get("analise_id", 0):
        st.session_state.sel_ids = {i for i, f in enumerate(frases) if f.get("s")}
        st.session_state.sel_inicial = set(st.session_state.sel_ids)
        st.session_state.sel_ver = 0
        st.session_state.sel_para = st.session_state.get("analise_id", 0)

    # ----- Toxicidade Extraída (montada a partir das caixinhas) -----
    if st.session_state.analise_concluida and frases:
        ids_sel = sorted(i for i in st.session_state.get("sel_ids", set()) if i < len(frases))
        with st.container(border=True):
            st.markdown("### 🚨 Toxicidade Extraída")
            if ids_sel:
                texto_final = '"' + " - ".join(frases[i]["t"].replace('"', "'") for i in ids_sel) + '"'
                st.caption(f"{len(ids_sel)} frase(s) selecionada(s). Ajuste as caixinhas em “Contexto integral do caso”. Copie pelo ícone no canto do quadro.")
                _mostrar_codigo(texto_final)
            else:
                st.info("Nenhuma frase selecionada. Marque as frases em “Contexto integral do caso”.")
    elif st.session_state.analise_concluida and toxicidade_extraida:
        with st.container(border=True):
            st.markdown("### 🚨 Toxicidade Extraída")
            st.markdown(
                f"<div style='background-color: #1e1e1e; padding: 15px; border-radius: 8px; line-height: 1.8; border-left: 4px solid #ff4b4b; color: #ff4b4b; font-weight: bold;'>{html.escape(toxicidade_extraida)}</div>",
                unsafe_allow_html=True
            )

    # ----- Conferência (fica na coluna esquerda para liberar espaço na direita) -----
    if st.session_state.analise_concluida and detalhes_md:
        with st.expander("🔎 Todas as ofensas detectadas (conferência)"):
            st.caption("✅ = está na Toxicidade Extraída · ➖ = detectada, mas fora do campo (para não ficar longo)")
            st.markdown(detalhes_md)

with col_saida:
    if st.session_state.analise_concluida:
        with st.container(border=True):
            st.markdown("### 📢 Veredito do Zeus")
            if st.session_state.arquivo_audio_atual is not None:
                st.audio(st.session_state.arquivo_audio_atual)

            if not st.session_state.ultimo_texto.strip():
                st.warning(veredito_final)
            else:
                st.success(veredito_final)

                if frases:
                    n_det = sum(1 for f in frases if f.get("d"))
                    st.markdown("**Contexto integral do caso**")
                    st.caption(f"{len(frases)} frases · {n_det} detectadas pelo Zeus (em vermelho) · {len(st.session_state.sel_ids)} selecionadas")

                    cf1, cf2 = st.columns(2)
                    with cf1:
                        so_detectadas = st.toggle("Só as detectadas", key="filtro_det")
                    with cf2:
                        st.button("↺ Restaurar seleção", on_click=_restaurar_selecao, use_container_width=True)

                    aid = st.session_state.get("analise_id", 0)
                    ver = st.session_state.get("sel_ver", 0)
                    try:
                        lista = st.container(height=ALTURA_LISTA, key="lista_frases")
                    except TypeError:
                        lista = st.container(height=ALTURA_LISTA)

                    with lista:
                        for i, f in enumerate(frases):
                            if so_detectadas and not f.get("d"):
                                continue
                            chave = f"cb_{aid}_{ver}_{i}"
                            rotulo = _md(f.get("t", ""))
                            if f.get("d"):
                                rotulo = f":red[{rotulo}]"
                            if f.get("r"):
                                rotulo += f"  :gray[· {f['r']}]"
                            st.checkbox(
                                rotulo,
                                value=(i in st.session_state.sel_ids),
                                key=chave,
                                on_change=_alternar_frase,
                                args=(i, chave),
                            )
                else:
                    st.markdown("**Contexto integral do caso:**")
                    st.text_area(
                        label="Transcrição",
                        value=st.session_state.ultimo_texto,
                        height=300,
                        disabled=True,
                        label_visibility="collapsed"
                    )
    else:
        with st.container(border=True):
            st.markdown("### ⏳ Aguardando caso...")
            st.write("Insira um report em texto ou um ficheiro de áudio no painel ao lado para ver o veredito do Zeus aparecer aqui!")