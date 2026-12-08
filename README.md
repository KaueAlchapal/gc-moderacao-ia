<p align="center">
  <img src="static/zeus_idle.webp" alt="Zeus" width="150">
</p>

<h1 align="center">Zeus</h1>

<p align="center">
  <strong>Assistente de IA para moderação e análise de denúncias em Counter-Strike 2</strong><br>
  Ferramenta interna do time de CX da Gamers Club
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Streamlit-aplicação-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit">
  <img src="https://img.shields.io/badge/Groq-inferência-F55036" alt="Groq">
  <img src="https://img.shields.io/badge/uso-interno-3F7FBF" alt="Uso interno">
</p>

---

## Visão geral

O Zeus analisa denúncias de comportamento em partidas de Counter-Strike 2. A entrada pode ser o áudio de um jogador, gerado pelo extrator de voz das demos, ou um log de chat em texto. A ferramenta transcreve o áudio, identifica as falas ofensivas, recomenda a punição prevista nas diretrizes do time e monta o texto de evidência no formato usado no registro.

O Zeus recomenda. A decisão final continua sendo do analista. O objetivo é reduzir o tempo gasto ouvindo áudios longos e manter critérios consistentes entre analistas.

## Recursos

- Transcrição de áudios de partida (WAV, MP3, M4A e OGG), inclusive arquivos longos.
- Análise de chats e logs colados como texto, ou de áudio e chat do mesmo jogador em conjunto.
- Recomendação de punição com justificativa e detalhamento por categoria de infração.
- Contexto integral do caso em lista, com as falas ofensivas já selecionadas. O analista pode desmarcar ou marcar outras.
- Texto de evidência (Toxicidade Extraída) gerado a partir da seleção, pronto para copiar.
- Painel de conferência com todas as ofensas detectadas e lista dos trechos de áudio descartados pelo filtro.
- Medição do tempo ganho em cada análise e indicadores de desempenho da equipe.

## Como funciona

```
 Áudio (.wav, .mp3, ...)                       Chat / log (texto)
          │                                            │
 Tratamento de áudio                                   │
 Transcrição (Whisper)                                 │
          └─────────────────────┬──────────────────────┘
                                ▼
                Segmentação em frases numeradas
                                ▼
          Classificação por categoria (modelo de linguagem)
                                ▼
         Aplicação das diretrizes (código determinístico)
                                ▼
       Recomendação  ·  Evidência literal  ·  Conferência
```

### 1. Entrada e segmentação

O texto, vindo da transcrição ou colado pelo analista, é dividido em frases curtas e numeradas. Antes de chegar ao modelo, o código marca expressões que dependem de contexto regional ou de uso, como gírias que funcionam como vocativo e termos usados de forma coloquial. Essas marcas acompanham a frase como informação adicional.

### 2. Classificação

Um modelo de linguagem recebe as frases numeradas e indica, para cada uma, as categorias de infração que se aplicam. Ele não decide punição. A temperatura é zero, o que mantém a resposta estável entre execuções. Textos longos são divididos em lotes para respeitar os limites da API.

### 3. Decisão

A punição é calculada em código, a partir das categorias e das contagens de ocorrências. Quando mais de uma regra é acionada, prevalece a mais grave. Como a mesma entrada leva à mesma decisão, o resultado é previsível e pode ser auditado.

### 4. Evidência

O texto de evidência é sempre copiado da transcrição, sem resumo nem paráfrase. O modelo aponta quais frases importam, e o sistema as reproduz tal como foram ditas.

### Princípios do projeto

| Princípio | Como se aplica |
|---|---|
| A IA classifica, o código decide | O modelo interpreta o texto. As diretrizes são aplicadas por regras explícitas e testáveis. |
| Evidência literal | A seleção reproduz a transcrição e não depende de reescrita do modelo. |
| Contagens em código | Repetições são contadas pelo sistema, e não estimadas pelo modelo. |
| Segunda camada de verificação | Listas de termos inequívocos complementam o modelo caso uma frase passe despercebida. |
| Falha controlada | Se a IA não responder, o Zeus segue com as regras automáticas e sinaliza o problema ao analista. |
| Transparência | O que foi detectado e o que foi descartado no áudio fica visível para conferência. |
| Entrada tratada como dado | O texto dos jogadores nunca é interpretado como instrução para o modelo. |

## Tratamento de áudio

Os áudios do extrator de voz têm volume e ruído muito variáveis. Antes da transcrição, o Zeus aplica as etapas abaixo.

1. Conversão para 16 kHz, mono e 16 bits.
2. Normalização de volume.
3. Nivelamento de falas baixas em relação às altas, sem amplificar o ruído de fundo.
4. Detecção de voz: apenas os trechos com fala seguem adiante, porque é no ruído de fundo que o Whisper tende a inventar frases.
5. Divisão em pedaços de cerca de 1 minuto e meio, com cortes feitos em pontos de baixo volume para não partir palavras.
6. Transcrição com tentativas automáticas em caso de falha de rede ou limite da API.
7. Filtro de alucinações conhecidas e de repetições em sequência. Trechos com termos sensíveis nunca são descartados, e tudo o que o filtro remove fica listado para consulta.

## Interface

- O formulário do caso recolhe após a análise, e o resultado ocupa a tela.
- O veredito aparece com cor proporcional à gravidade, seguido do motivo e do detalhamento.
- A lista de frases permite ajustar a evidência e acompanha o texto final em tempo real.
- O mascote Zeus indica o estado do sistema: aguardando, analisando, concluído ou erro. O estado vem de eventos reais da aplicação.

## Indicadores de desempenho

A cada análise o Zeus compara o próprio tempo com uma estimativa conservadora do tempo manual.

- **Áudio:** duração do arquivo, equivalente a ouvi-lo por inteiro. Se houver chat complementar, soma-se o tempo de leitura.
- **Texto:** tempo de leitura a 200 palavras por minuto.
- **Ganho:** tempo manual estimado menos o tempo do Zeus, mostrado também em percentual. Quando o Zeus não é mais rápido, o cartão não aparece.

A barra lateral exibe o tempo médio de análise, o número de análises e o tempo economizado pela equipe. Esses valores ficam em memória e zeram quando o serviço reinicia.

## Tecnologias

| Camada | Tecnologia |
|---|---|
| Interface | Streamlit |
| Transcrição | Whisper large-v3, via Groq |
| Classificação | openai/gpt-oss-120b, via Groq |
| Processamento de áudio | pydub, FFmpeg e NumPy |
| Hospedagem | Streamlit Community Cloud |
| Automação | GitHub Actions com Playwright, para manter o app ativo |

## Estrutura do repositório

| Arquivo | Função |
|---|---|
| `app.py` | Interface, fluxo da análise e exibição dos resultados |
| `ai_service.py` | Segmentação, classificação, decisão e montagem da evidência |
| `audio_service.py` | Tratamento de áudio e transcrição |
| `zeus_mascote.py` | Controle de estados e componente visual do mascote |
| `zeus_metricas.py` | Cálculo do tempo ganho e indicadores da equipe |
| `auth.py` | Controle de acesso e limite de uso para convidados |
| `data_manager.py` | Leitura da base de referência |
| `casos.csv` | Base de casos anteriores, mantida como referência histórica. Não participa da classificação atual. |
| `static/` | Animações do mascote |
| `.streamlit/config.toml` | Tema e servidor de arquivos estáticos |
| `.github/workflows/manter-acordado.yml` | Visita periódica ao app para evitar hibernação |
| `requirements.txt` e `packages.txt` | Dependências Python e do sistema (FFmpeg) |

## Configuração

### Execução local

```bash
git clone https://github.com/KaueAlchapal/gc-moderacao-ia.git
cd gc-moderacao-ia
pip install -r requirements.txt
streamlit run app.py
```

O FFmpeg precisa estar instalado no sistema. A interface usa recursos de versões recentes do Streamlit, como ícones Material e contêineres com chave.

### Credenciais

As credenciais ficam em `.streamlit/secrets.toml`, que não é versionado, ou nos Secrets do Streamlit Cloud:

```toml
GROQ_API_KEY_AUDIO = "..."
GROQ_API_KEY_TEXT  = "..."
SENHA_ZEUS         = "..."
```

### Streamlit Cloud

1. Conectar o repositório e informar os Secrets.
2. Manter o `ffmpeg` no `packages.txt`.
3. Após alterar o `config.toml`, reiniciar o app em Manage app → Reboot app.

### Manter o app ativo

O workflow do GitHub Actions visita o app a cada 3 horas. Ele depende do segredo `APP_URL` (endereço do app), cadastrado em Settings → Secrets and variables → Actions.

## Privacidade e segurança

- Chaves e senhas ficam fora do código e do repositório.
- Os conteúdos analisados são enviados à API da Groq para transcrição e classificação, conforme os termos do serviço.
- Os arquivos de áudio são processados em arquivos temporários, removidos ao fim da análise.
- O Zeus não mantém histórico de casos. A sessão guarda apenas o resultado em exibição e os indicadores agregados.
- O acesso é protegido por senha, com limite de uso para convidados.

## Limitações conhecidas

- A análise é feita sobre texto. Tom de voz, ironia e brincadeiras entre amigos não são captados, então casos ambíguos pedem a conferência do analista.
- O Whisper pode errar palavras em áudios ruins ou com falas sobrepostas.
- O plano gratuito da Groq impõe limites de uso por minuto. O Zeus repete a requisição automaticamente, mas a resposta pode demorar em períodos de pico.
- Os indicadores da equipe são voláteis e não substituem um registro histórico.

## Evolução do projeto

- Primeira versão com Gemini Flash Lite e extração feita no próprio prompt.
- Migração para a Groq (Whisper e gpt-oss-120b), por latência e limites de uso.
- Separação entre classificação (IA) e decisão (código), com evidência literal da transcrição.
- Seleção da evidência pelo analista, com cópia direta do texto final.
- Segunda versão do tratamento de áudio, com nivelamento de volume, detecção de voz e filtros auditáveis.
- Nova interface, mascote e indicadores de tempo.

## Próximos passos

- Reproduzir o áudio a partir da frase selecionada.
- Dividir frases pelas pausas da fala, usando a marcação de tempo por palavra do Whisper.
- Ampliar a cobertura de termos em inglês e espanhol.

## Responsabilidade de uso

As recomendações do Zeus servem de apoio à decisão e não substituem a avaliação do analista. Em caso de divergência, vale o julgamento humano.

Projeto mantido por [@KaueAlchapal](https://github.com/KaueAlchapal).
