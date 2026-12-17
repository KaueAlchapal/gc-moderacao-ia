"""Casos de exemplo fictícios para testar o Zeus (sem dados reais de jogadores)."""
import io
import os

PASTA = "exemplos"
ARQUIVOS_AUDIO = ["caso_audio.wav", "caso_audio.mp3"]

CASO_TEXTO = (
    "[12:01] Jogador_A: bora rushar B, eu entro primeiro\n"
    "[12:01] Jogador_B: ok, smoke no tapete\n"
    "[12:02] Jogador_A: você é um lixo, não sabe jogar\n"
    "[12:02] Jogador_A: cala a boca, seu negro escuro\n"
    "[12:03] Jogador_B: calma, foi mal\n"
    "[12:03] Jogador_A: vai tomar no cu, joga muito mal\n"
    "[12:04] Jogador_A: você é mulher sua puta, nem sabe mirar\n"
    "[12:05] Jogador_C: pessoal, vamos focar no round\n"
)


class ArquivoExemplo(io.BytesIO):
    """Imita um arquivo enviado pelo usuário (tem nome e getvalue)."""

    def __init__(self, nome, dados):
        super().__init__(dados)
        self.name = nome


def _caminho_audio():
    """Primeiro áudio (.wav, .mp3, .m4a, .ogg) encontrado na pasta de exemplos, com qualquer nome."""
    if not os.path.isdir(PASTA):
        return None
    for nome in sorted(os.listdir(PASTA)):
        if nome.lower().endswith((".wav", ".mp3", ".m4a", ".ogg")):
            return os.path.join(PASTA, nome)
    return None


def tem_audio():
    return _caminho_audio() is not None


def audio_exemplo():
    caminho = _caminho_audio()
    if not caminho:
        return None
    with open(caminho, "rb") as f:
        return ArquivoExemplo(os.path.basename(caminho), f.read())