import os
import time

import streamlit as st

try:
    from zeus_mascote import ZeusAssistant
except Exception:  # o mascote nunca pode impedir o login
    ZeusAssistant = None

README_URL = "https://github.com/KaueAlchapal/gc-moderacao-ia/blob/main/README.md"
LIMITE_CONVIDADO = 2
VERSAO = "2.0"
VALIDADE_LOGIN_HORAS = 24  # login Google mais antigo que isso pede novo login (0 = desliga)

CSS_LOGIN = """
<style>
.zl-hero { animation: zl-in 0.5s ease-out; }
.zl-badge {
    display: inline-block; padding: 0.2rem 0.7rem; border: 1px solid #2B3F63; border-radius: 999px;
    color: #8FB4E3; font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase;
    background: rgba(63,127,191,0.10);
}
.zl-titulo { font-size: 3rem; font-weight: 800; line-height: 1.05; margin: 0.6rem 0 0.3rem; letter-spacing: -0.01em; }
.zl-titulo span { color: #3F7FBF; }
.zl-sub { font-size: 1.25rem; font-weight: 600; color: #E8EEF7; margin-bottom: 0.6rem; }
.zl-lead { color: #9FB3CF; font-size: 1.02rem; line-height: 1.6; max-width: 38rem; }
.zl-passos { display: grid; gap: 0.6rem; margin: 1.4rem 0 1.1rem; max-width: 38rem; }
.zl-passo {
    display: flex; gap: 0.8rem; align-items: flex-start; padding: 0.7rem 0.9rem; border-radius: 12px;
    background: rgba(255,255,255,0.04); border: 1px solid #1F2E4A;
}
.zl-n {
    flex: 0 0 auto; width: 1.7rem; height: 1.7rem; border-radius: 50%; background: #3F7FBF; color: #fff;
    font-weight: 700; display: flex; align-items: center; justify-content: center; font-size: 0.9rem;
}
.zl-passo b { display: block; color: #E8EEF7; font-size: 0.98rem; }
.zl-passo span { color: #9FB3CF; font-size: 0.88rem; }
.zl-feat { display: grid; grid-template-columns: 1fr 1fr; gap: 0.6rem; max-width: 38rem; }
.zl-tile { padding: 0.65rem 0.8rem; border-radius: 10px; border-left: 3px solid #3F7FBF; background: rgba(63,127,191,0.07); }
.zl-tile b { display: block; font-size: 0.88rem; color: #E8EEF7; }
.zl-tile span { color: #8FA3BF; font-size: 0.78rem; line-height: 1.4; }
.zl-nota { color: #6F84A3; font-size: 0.76rem; margin-top: 1rem; max-width: 38rem; line-height: 1.5; }
.zl-rodape { text-align: center; color: #5F7391; font-size: 0.72rem; margin-top: 0.4rem; }
.stApp [data-testid="stMainBlockContainer"] { max-width: 1180px !important; margin: 0 auto !important; }
.st-key-btn_google button[kind] {
    position: relative; overflow: hidden; min-height: 2.8rem; padding-left: 3.2rem !important;
    background: #4285F4 !important; border: 1px solid #4285F4 !important; border-radius: 4px !important;
    color: #fff !important; font-weight: 600 !important; box-shadow: 0 1px 3px rgba(0,0,0,0.35);
}
.st-key-btn_google button[kind]::before {
    content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 2.8rem;
    background: #fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 48 48'%3E%3Cpath fill='%23EA4335' d='M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z'/%3E%3Cpath fill='%234285F4' d='M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z'/%3E%3Cpath fill='%23FBBC05' d='M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z'/%3E%3Cpath fill='%2334A853' d='M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z'/%3E%3C/svg%3E") center / 1.35rem no-repeat;
}
.st-key-btn_google button[kind]:hover { background: #3A78E0 !important; border-color: #3A78E0 !important; box-shadow: 0 2px 8px rgba(66,133,244,0.45); }
@keyframes zl-in { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
</style>
"""


# ---------------------------------------------------------------------------
# Parâmetros da URL (compatível com versões antigas do Streamlit)
# ---------------------------------------------------------------------------
def _ler_params():
    try:
        return st.query_params.get("auth", ""), st.query_params.get("guest", "")
    except AttributeError:
        params = st.experimental_get_query_params()
        return params.get("auth", [""])[0], params.get("guest", [""])[0]


def _definir_param(**kwargs):
    try:
        for chave, valor in kwargs.items():
            st.query_params[chave] = valor
    except AttributeError:
        st.experimental_set_query_params(**kwargs)


def _limpar_params():
    try:
        st.query_params.clear()
    except AttributeError:
        st.experimental_set_query_params()


# ---------------------------------------------------------------------------
# Login com Google Workspace (opcional, controlado pelos Secrets)
#
# Secrets (além do bloco [auth] / [auth.google] do Streamlit):
#   [acesso]
#   login_google_ativo = true
#   dominio_workspace = "seudominio.com.br"
#   permitir_chave = true            # false desliga a chave e o link ?auth=
#   emails_permitidos = []           # opcional: lista fechada de e-mails
#   validade_login_horas = 24        # opcional
# ---------------------------------------------------------------------------
def _config_acesso():
    try:
        bruto = dict(st.secrets.get("acesso", {}))
    except Exception:
        bruto = {}
    cfg = {
        "google_ativo": bool(bruto.get("login_google_ativo", False)),
        "dominio": str(bruto.get("dominio_workspace", "")).strip().lower(),
        "emails": [str(e).strip().lower() for e in (bruto.get("emails_permitidos") or [])],
        "horas": float(bruto.get("validade_login_horas", VALIDADE_LOGIN_HORAS)),
        "permitir_chave": bool(bruto.get("permitir_chave", True)),
    }
    if not hasattr(st, "login") or not hasattr(st, "user"):  # Streamlit antigo, sem st.login
        cfg["google_ativo"] = False
    if not cfg["google_ativo"]:
        cfg["permitir_chave"] = True  # nunca deixa o app sem nenhuma forma de entrar
    return cfg


def _usuario_logado():
    try:
        return bool(getattr(st.user, "is_logged_in", False))
    except Exception:
        return False


def validar_usuario_google(user, cfg, agora=None):
    """Confere se a conta que entrou no Google pode usar o Zeus. Retorna (ok, motivo)."""
    if not getattr(user, "is_logged_in", False):
        return False, ""
    email = str(getattr(user, "email", "") or "").strip().lower()
    if getattr(user, "email_verified", False) is not True:
        return False, "O Google não confirmou o e-mail desta conta."
    if not cfg["dominio"]:
        return False, "Login Google sem domínio configurado. Avise o responsável pelo Zeus."
    if str(getattr(user, "hd", "") or "").strip().lower() != cfg["dominio"] or not email.endswith("@" + cfg["dominio"]):
        return False, "Use a conta do Workspace da empresa, não uma conta pessoal."
    if cfg["emails"] and email not in cfg["emails"]:
        return False, "Esta conta da empresa ainda não tem acesso ao Zeus."
    if cfg["horas"] > 0:
        iat = getattr(user, "iat", None)
        agora = time.time() if agora is None else agora
        if not isinstance(iat, (int, float)) or agora - iat > cfg["horas"] * 3600:
            return False, "Sua sessão expirou. Entre com o Google novamente."
    return True, ""


# ---------------------------------------------------------------------------
# Autenticação
# ---------------------------------------------------------------------------
def inicializar_autenticacao():
    cfg = _config_acesso()
    senha_correta = os.environ.get("SENHA_ZEUS")
    senha_url, convidado_url = _ler_params()

    if 'is_admin' not in st.session_state:
        st.session_state.is_admin = cfg["permitir_chave"] and (senha_url == senha_correta)

    if 'guest_mode' not in st.session_state:
        st.session_state.guest_mode = (convidado_url == "true")

    if 'guest_uses' not in st.session_state:
        st.session_state.guest_uses = 0

    if 'admin_google' not in st.session_state:
        st.session_state.admin_google = False

    # Revalidado a cada interação: se o login passar de 24h, a sessão cai sozinha.
    st.session_state.google_motivo = ""
    if cfg["google_ativo"]:
        ok, motivo = validar_usuario_google(st.user, cfg)
        st.session_state.google_motivo = motivo
        if ok:
            st.session_state.is_admin = True
            st.session_state.admin_google = True
        elif st.session_state.admin_google:
            st.session_state.is_admin = False
            st.session_state.admin_google = False


def _html_hero():
    passos = [
        ("1", "Envie o caso", "Áudio extraído da partida ou chat/log em texto."),
        ("2", "O Zeus analisa", "Transcreve, classifica cada fala e aplica as diretrizes do time."),
        ("3", "Você decide", "Recebe a recomendação e a evidência pronta para copiar."),
    ]
    diferenciais = [
        ("Transcrição precisa", "Whisper large-v3, com tratamento de áudio para falas baixas e ruído."),
        ("Classificação por IA", "A IA classifica cada fala. A punição é decidida por regras em código."),
        ("Evidência literal", "O texto de evidência é copiado da transcrição, sem resumo nem paráfrase."),
        ("Decisão humana", "O Zeus recomenda. A palavra final é sempre do analista."),
    ]
    html_passos = "".join(
        f'<div class="zl-passo"><div class="zl-n">{n}</div><div><b>{t}</b><span>{d}</span></div></div>'
        for n, t, d in passos
    )
    html_dif = "".join(f'<div class="zl-tile"><b>{t}</b><span>{d}</span></div>' for t, d in diferenciais)
    return (
        '<div class="zl-hero">'
        '<span class="zl-badge">Ferramenta interna · CX</span>'
        '<div class="zl-titulo">Zeus <span>IA</span></div>'
        '<div class="zl-sub">Moderação inteligente para o time de CX da Gamers Club</div>'
        '<div class="zl-lead">O Zeus analisa denúncias de comportamento em partidas de Counter-Strike 2. '
        'Transcreve o áudio do jogador, identifica as falas ofensivas e recomenda a punição prevista nas '
        'diretrizes do time, com a evidência pronta para o registro.</div>'
        f'<div class="zl-passos">{html_passos}</div>'
        f'<div class="zl-feat">{html_dif}</div>'
        '<div class="zl-nota">O conteúdo analisado é processado por um provedor de IA externo e não fica '
        'armazenado no Zeus. Apenas números agregados de uso (tempos e contagens) são registrados.</div>'
        '</div>'
    )


def verificar_acesso():
    senha_correta = os.environ.get("SENHA_ZEUS", "cx_admin")

    if st.session_state.is_admin or st.session_state.guest_mode:
        return

    st.markdown(CSS_LOGIN, unsafe_allow_html=True)

    col_hero, col_acesso = st.columns([1.15, 1], gap="large", vertical_alignment="center")

    with col_hero:
        if os.path.exists("logo.png"):
            st.image("logo.png", width=54)
        st.markdown(_html_hero(), unsafe_allow_html=True)

    with col_acesso:
        with st.container(border=True):
            if ZeusAssistant is not None:
                st.markdown(ZeusAssistant.html("idle", "Olá! Eu sou o Zeus.", "login"), unsafe_allow_html=True)

            aba_equipe, aba_visitante = st.tabs([":material/shield: Equipe GC", ":material/person: Visitante"])

            with aba_equipe:
                cfg = _config_acesso()
                st.caption("Acesso ilimitado para a operação diária.")
                if cfg["google_ativo"]:
                    if st.button("Fazer login com o Google", key="btn_google", use_container_width=True):
                        st.login("google")
                    if st.session_state.get("google_motivo"):
                        st.error(st.session_state.google_motivo)
                        if st.button(":material/swap_horiz: Usar outra conta", use_container_width=True):
                            st.logout()
                    if cfg["permitir_chave"]:
                        st.caption("Ou use a chave corporativa:")
                if cfg["permitir_chave"]:
                    with st.form("form_login_equipe", clear_on_submit=False):
                        senha_input = st.text_input(
                            "Chave corporativa", type="password", placeholder="Insira a chave...",
                            label_visibility="collapsed",
                        )
                        entrar = st.form_submit_button(
                            "Entrar no Zeus", type="secondary" if cfg["google_ativo"] else "primary",
                            use_container_width=True,
                        )
                    if entrar:
                        if senha_input == senha_correta:
                            st.session_state.is_admin = True
                            _definir_param(auth=senha_correta)
                            st.rerun()
                        else:
                            st.error("Chave inválida.")

            with aba_visitante:
                st.caption(
                    f"Conheça o Zeus na prática: {LIMITE_CONVIDADO} análises de teste, com casos de exemplo "
                    "prontos ou com um texto seu."
                )
                st.caption("Use apenas conteúdo fictício. Não envie dados reais de jogadores.")
                if st.button(":material/login: Entrar como visitante", use_container_width=True):
                    st.session_state.guest_mode = True
                    _definir_param(guest="true")
                    st.rerun()

            st.link_button(":material/menu_book: Saiba mais sobre o Zeus", README_URL, use_container_width=True)

        st.markdown(f"<div class='zl-rodape'>Uso interno · Gamers Club · v{VERSAO}</div>", unsafe_allow_html=True)

    st.stop()


def bloqueio_limite_convidado():
    if not st.session_state.is_admin and st.session_state.guest_uses >= LIMITE_CONVIDADO:
        st.error("Limite de testes atingido. Entre com a chave da equipe para continuar usando.")
        return True
    return False


def registrar_uso_convidado():
    if not st.session_state.is_admin:
        st.session_state.guest_uses += 1


def sair():
    """Volta para a tela de login."""
    st.session_state.is_admin = False
    st.session_state.guest_mode = False
    st.session_state.analise_concluida = False
    st.session_state.ultimo_texto = ""
    st.session_state.ultima_recomendacao = ""
    st.session_state.arquivo_audio_atual = None
    _limpar_params()
    if st.session_state.get("admin_google") or (_config_acesso()["google_ativo"] and _usuario_logado()):
        st.session_state.admin_google = False
        st.logout()  # encerra também a sessão do Google (e já recarrega o app)
    else:
        st.rerun()