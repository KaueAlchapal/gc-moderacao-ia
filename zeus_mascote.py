"""Mascote Zeus: controlador de estados (ZeusStateManager) e componente visual (ZeusAssistant)."""
import html
import re

EXT_MASCOTE = "webp"      # se as imagens não carregarem no Streamlit Cloud, veja a nota no teste
URL_BASE = "/app/static"
TEMPO_SUCESSO_S = 8       # segundos de comemoração antes de voltar ao estado idle

ARQUIVOS = {
    "idle": "zeus_idle",
    "thinking": "zeus_pensando",
    "success": "zeus_sucesso",
    "alert": "zeus_alerta",
}
PRIORIDADE = {"alert": 3, "thinking": 2, "success": 1, "idle": 0}
MSG_IDLE = "Pronto para o próximo caso."

CSS_MASCOTE = """
.zeus { display: flex; flex-direction: column; align-items: center; gap: 0.3rem; animation: zeus-in 0.4s ease-out; }
.zeus-box { position: relative; width: 10rem; height: 10rem; }
.zeus .zi {
    position: absolute; inset: 0; width: 100%; height: 100%;
    object-fit: contain; object-position: center bottom;
    opacity: 0; transition: opacity 0.35s ease; pointer-events: none; user-select: none;
}
.zeus[data-s="idle"] .z-idle,
.zeus[data-s="thinking"] .z-thinking,
.zeus[data-s="alert"] .z-alert { opacity: 1; }
.zeus[data-s="success"] .z-success { animation: zeus-sai __T__ forwards; }
.zeus[data-s="success"] .z-idle { animation: zeus-entra __T__ forwards; }

.zeus-msg { display: grid; justify-items: center; text-align: center; font-size: 0.85rem; line-height: 1.3; color: #9FB3CF; min-height: 2.4rem; max-width: 13rem; }
.zeus-msg .zm { grid-area: 1 / 1; }
.zeus:not([data-s="success"]) .zm-b { display: none; }
.zeus[data-s="success"] .zm-a { animation: zeus-sai __T__ forwards; }
.zeus[data-s="success"] .zm-b { opacity: 0; animation: zeus-entra __T__ forwards; }
.zeus[data-s="alert"] .zm-a { color: #F29A8E; }
.zeus[data-s="thinking"] .zm-a { color: #7FB0E6; }

@keyframes zeus-sai { 0%, 90% { opacity: 1; } 100% { opacity: 0; } }
@keyframes zeus-entra { 0%, 90% { opacity: 0; } 100% { opacity: 1; } }
@keyframes zeus-in { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
""".replace("__T__", f"{TEMPO_SUCESSO_S}s")


class ZeusStateManager:
    """Decide o estado do mascote a partir de eventos reais do app."""

    FALHA_IA = "A IA não respondeu"
    FALHA_TRANSCRICAO = "A transcrição falhou"
    FALHA_MODELO = "O modelo falhou"

    @staticmethod
    def resolver(*estados):
        """Prioridade: alert > thinking > success > idle."""
        return max(estados, key=lambda e: PRIORIDADE.get(e, 0))

    @staticmethod
    def mensagem_erro(erro):
        txt = str(erro).lower()
        if "429" in txt or "rate" in txt or "quota" in txt or "limit" in txt:
            return "Limite de uso da IA atingido. Aguarde um instante e tente de novo."
        if "413" in txt or "token" in txt or "too large" in txt:
            return "O conteúdo é grande demais para a IA. Tente um trecho menor."
        return "Algo deu errado e a análise não terminou."

    @classmethod
    def estado_atual(cls, concluida, resposta="", erro=None):
        """Devolve (estado, mensagem) com base no que realmente aconteceu."""
        if erro:
            return "alert", erro
        if not concluida:
            return "idle", MSG_IDLE
        texto = resposta or ""
        if cls.FALHA_IA in texto:
            return "alert", "A IA falhou em parte da análise. Revise o resultado manualmente."
        if not texto.strip() or cls.FALHA_TRANSCRICAO in texto or cls.FALHA_MODELO in texto:
            return "alert", "A análise não foi concluída. Tente novamente."
        m = re.search(r"Recomendo \*\*(.+?)\*\*", texto)
        nivel = m.group(1) if m else "concluída"
        return "success", f"Análise concluída: {nivel}."


class ZeusAssistant:
    """Componente visual do mascote."""

    @staticmethod
    def html(estado, mensagem, run_id=0):
        if estado not in ARQUIVOS:
            estado = "idle"
        imgs = ""
        for nome, arquivo in ARQUIVOS.items():
            alt = "Zeus" if nome == estado else ""
            imgs += f'<img class="zi z-{nome}" src="{URL_BASE}/{arquivo}.{EXT_MASCOTE}" alt="{alt}">'
        msg = html.escape(mensagem or "")
        msg_idle = html.escape(MSG_IDLE)
        return (
            f'<div class="zeus" data-s="{estado}" data-run="{html.escape(str(run_id))}">'
            f'<div class="zeus-box">{imgs}</div>'
            f'<div class="zeus-msg"><span class="zm zm-a">{msg}</span><span class="zm zm-b">{msg_idle}</span></div>'
            f'</div>'
        )

    @staticmethod
    def renderizar(slot, estado, mensagem, run_id=0):
        try:
            slot.markdown(ZeusAssistant.html(estado, mensagem, run_id), unsafe_allow_html=True)
        except Exception:
            pass  # o mascote nunca pode derrubar o app