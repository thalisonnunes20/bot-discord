# Discord Bot Multifuncional (Musica, Memes, Imagens e YouTube)

[English](README.md) | **Português (Brasil)**

Bot para Discord desenvolvido em Python (`discord.py`) com suporte a transmissao de audio em canais de voz com criptografia DAVE (`davey`), painel interativo de memes, busca de imagens via API do Rule34 e notificacoes automaticas de videos e lives do YouTube.

O projeto ja conta com `Dockerfile`, `docker-compose.yml` e pipeline de GitHub Actions que compila e publica automaticamente a imagem multi-arquitetura (`linux/amd64` e `linux/arm64`) no GitHub Container Registry (`ghcr.io`), permitindo instalacao e atualizacao direta via Portainer.

---

## Sumario

1. [Funcionalidades](#funcionalidades)
2. [Variaveis de Ambiente](#variaveis-de-ambiente)
3. [Onde Obter Cada Chave e ID](#onde-obter-cada-chave-e-id)
4. [Instalacao via Portainer (Recomendado)](#instalacao-via-portainer-recomendado)
5. [Instalacao via Docker Compose (CLI)](#instalacao-via-docker-compose-cli)
6. [Execucao Local (Desenvolvimento e Testes)](#execucao-local-desenvolvimento-e-testes)
7. [Estrutura do Repositorio](#estrutura-do-repositorio)

---

## Funcionalidades

### 1. Player de Musica (`cogs/music.py`)
- **Painel persistente** criado automaticamente no canal configurado (`MUSIC_CHANNEL_ID`), limpando mensagens antigas do bot.
- **Reproducao por link direto ou playlist:** ao enviar uma URL do YouTube (video ou playlist) no chat ou pelo botao de busca, a musica entra na fila e comeca a tocar imediatamente sem perguntas intermediarias.
- **Pesquisa por texto com selecao:** ao digitar o nome de uma musica (no chat ou no modal de busca), o bot retorna ate **5 opcoes** em um menu suspenso para voce escolher qual deseja tocar.
- **Controles completos no painel:** Anterior, Pausar/Retomar, Pular, Parar e desconectar, Lupa de busca, Embaralhar fila, Modo de repeticao (desligado, faixa atual ou fila completa) e Volume (`10%` a `200%`).
- **Extracao resiliente:** utiliza `yt-dlp` com runtime `Deno` + `yt-dlp-ejs` para resolver desafios do YouTube, prioridade para streams de audio HLS (`m3u8`) e suporte opcional a `cookies.txt`.

### 2. Painel de Memes (`cogs/memes.py`)
- **Painel interativo** no canal `MEME_CHANNEL_ID` com limpeza automatica de mensagens de usuarios no canal.
- **Subreddits PT-BR e EN:** busca direta na API JSON do Reddit (`hot`, `top` da semana e `rising`) com fallback automatico para `meme-api.com`.
- **Controles:** Novo Meme, BR Aleatorio (sorteia um subreddit em portugues), Trocar Subreddit (menu dividido entre PT-BR e EN), contadores de Like/Cringe e botao para limpar o historico anti-repeticao.

### 3. Painel de Imagens (`cogs/images.py`)
- **Painel integrado a API do Rule34** no canal `IMAGE_CHANNEL_ID`.
- **Modal de tags:** alteracao dinamica das tags pesquisadas ou modo `random`.
- **Paginacao aleatoria e filtro de recencia:** evita repeticao excessiva sorteando paginas e filtrando os resultados mais recentes quando ha volume suficiente de posts.

### 4. Notificacoes do YouTube (`cogs/youtube.py`)
- **Videos novos (RSS gratuito):** monitora o feed RSS do canal (`YOUTUBE_CHANNEL_ID`) a cada 3 minutos sem consumir cota da API do Google.
- **Deteccao de lives:** consulta a YouTube Data API v3 (`YOUTUBE_API_KEY`) em intervalo configuravel (`YOUTUBE_LIVE_CHECK_MINUTES`, padrao `15` minutos) para manter o consumo dentro da cota diaria gratuita, com pausa automatica de 60 minutos caso receba erro `403` ou `429`.
- **Persistencia:** salva o ultimo `video_id` notificado em `youtube_cache.json` dentro do volume `/app/data` para nao enviar notificacoes duplicadas ao reiniciar o container.

---

## Variaveis de Ambiente

Modulos cujo ID de canal ficar em `0` ou sem as credenciais correspondentes permanecem inativos sem impedir o funcionamento do restante do bot.

| Variavel | Obrigatoria | Padrao | Descricao |
|---|---|---|---|
| `DISCORD_TOKEN` | Sim | - | Token do bot criado no Discord Developer Portal. |
| `MUSIC_CHANNEL_ID` | Nao | `0` | ID do canal de texto onde o painel de musica sera exibido. |
| `MEME_CHANNEL_ID` | Nao | `0` | ID do canal de texto onde o painel de memes sera exibido. |
| `IMAGE_CHANNEL_ID` | Nao | `0` | ID do canal de texto onde o painel de imagens sera exibido. |
| `RULE34_USER_ID` | Nao | `""` | User ID da conta no Rule34 (obrigatorio para usar o modulo de imagens). |
| `RULE34_API_KEY` | Nao | `""` | API Key completa de 128 caracteres da conta no Rule34. |
| `YOUTUBE_API_KEY` | Nao | `""` | Chave da YouTube Data API v3 (usada para detectar lives). |
| `YOUTUBE_CHANNEL_ID` | Nao | `""` | ID do canal do YouTube monitorado (formato `UC...`). |
| `YOUTUBE_NOTIFY_CHANNEL_ID` | Nao | `0` | ID do canal do Discord onde os avisos de video/live serao postados. |
| `YOUTUBE_LIVE_CHECK_MINUTES` | Nao | `15` | Intervalo em minutos entre consultas de live na YouTube Data API. |
| `BOT_ACTIVITY` | Nao | `Use o Chat de Comandos` | Texto exibido no status "Jogando" do bot no Discord. |
| `LOG_LEVEL` | Nao | `INFO` | Nivel de log (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |
| `YOUTUBE_CACHE_FILE` | Nao | `youtube_cache.json` | Caminho do arquivo de cache de videos (no Docker: `/app/data/youtube_cache.json`). |
| `YOUTUBE_COOKIES_FILE` | Nao | `cookies.txt` | Caminho opcional do arquivo de cookies do YouTube (no Docker: `/app/data/cookies.txt`). |
| `LOG_FILE` | Nao | `bot.log` | Caminho do arquivo de log com rotacao automatica de 5 MB x 3 arquivos (no Docker: `/app/data/bot.log`). |

---

## Onde Obter Cada Chave e ID

### 1. Discord Bot Token e Permissoes (`DISCORD_TOKEN`)
1. Acesse o [Discord Developer Portal](https://discord.com/developers/applications) e clique em **New Application**.
2. No menu lateral, acesse **Bot**.
3. Clique em **Reset Token** (ou **View Token**) e copie o valor gerado para `DISCORD_TOKEN`.
4. Na mesma pagina, em **Privileged Gateway Intents**, ative as tres opcoes:
   - **Presence Intent**
   - **Server Members Intent**
   - **Message Content Intent**
5. Salve as alteracoes (**Save Changes**).
6. Para convidar o bot ao seu servidor:
   - Acesse **OAuth2** -> **URL Generator**.
   - Em **Scopes**, marque `bot`.
   - Em **Bot Permissions**, marque `Administrator` (ou as permissoes necessarias: ler/enviar mensagens, gerenciar mensagens, incorporar links, conectar e falar em canais de voz).
   - Abra a URL gerada no navegador e adicione o bot ao servidor.

### 2. IDs dos Canais do Discord (`MUSIC_CHANNEL_ID`, `MEME_CHANNEL_ID`, `IMAGE_CHANNEL_ID`, `YOUTUBE_NOTIFY_CHANNEL_ID`)
1. No aplicativo do Discord, abra **Configuracoes de Usuario** -> **Avancado**.
2. Ative o **Modo Desenvolvedor** (**Developer Mode**).
3. Clique com o botao direito no canal desejado no servidor e selecione **Copiar ID do canal** (**Copy Channel ID**).
4. Repita para cada canal que deseja ativar (crie canais dedicados para musica, memes e imagens, pois o bot apaga mensagens antigas nesses canais para manter o painel fixo no topo).

### 3. Credenciais do Rule34 (`RULE34_USER_ID` e `RULE34_API_KEY`)
A API do Rule34 exige autenticacao obrigatoria.
1. Crie uma conta ou faca login em `rule34.xxx`.
2. Acesse **My Account** -> **Options**.
3. Localize a secao **API Access Credentials** e gere ou visualize suas credenciais.
4. Sera exibida uma string contendo `&api_key=...&user_id=...`.
5. Copie **apenas o numero** de `user_id` para `RULE34_USER_ID`.
6. Copie **todos os 128 caracteres** de `api_key` para `RULE34_API_KEY` (cuidado ao copiar de terminais ou editores com quebra de linha, pois chaves truncadas retornam erro `Missing authentication`).

### 4. YouTube Data API v3 e ID do Canal (`YOUTUBE_API_KEY` e `YOUTUBE_CHANNEL_ID`)
1. Acesse o [Google Cloud Console](https://console.cloud.google.com/) e crie ou selecione um projeto.
2. No menu **APIs e Servicos** -> **Biblioteca**, pesquise por **YouTube Data API v3** e clique em **Ativar**.
3. Acesse **APIs e Servicos** -> **Credenciais**, clique em **Criar credenciais** -> **Chave de API** e copie a chave para `YOUTUBE_API_KEY`.
4. Para pegar o `YOUTUBE_CHANNEL_ID` (que comeca com `UC`):
   - Abra o canal do YouTube no navegador, clique em **...mais** na descricao e depois em **Compartilhar canal** -> **Copiar ID do canal**.
   - Caso prefira apenas notificacoes de videos novos via RSS (sem lives), basta preencher `YOUTUBE_CHANNEL_ID` e `YOUTUBE_NOTIFY_CHANNEL_ID`, deixando `YOUTUBE_API_KEY` vazio.

### 5. Cookies do YouTube (Opcional - `cookies.txt`)
Se o IP do seu servidor VPS sofrer bloqueio do YouTube ("Sign in to confirm you're not a bot"):
1. Instale uma extensao no navegador como **Get cookies.txt LOCALLY**.
2. Faca login no YouTube em uma aba anonima/dedicada.
3. Exporte os cookies no formato Netscape para um arquivo chamado `cookies.txt`.
4. Coloque esse arquivo no diretorio mapeado para `/app/data/cookies.txt` no servidor e reinicie o container.

---

## Instalacao via Portainer (Recomendado)

A imagem Docker e compilada automaticamente pelo GitHub Actions a cada push na branch `main` e publicada em:

`ghcr.io/thalisonnunes20/bot-music-discord:latest`

### Passo 1: Garantir acesso a imagem no GHCR
Por padrao, pacotes recem-criados no GitHub Packages podem iniciar como **Private**.
- **Opcao A (Mais simples - Tornar o pacote publico):**
  1. No GitHub, acesse seu perfil -> **Packages** -> `bot-music-discord`.
  2. Clique em **Package settings** -> **Change visibility** -> **Public**.
- **Opcao B (Manter privado):**
  1. Crie um **Personal Access Token (classic)** no GitHub com permissao `read:packages`.
  2. No Portainer, va em **Registries** -> **Add registry** -> **Custom registry**, informe URL `ghcr.io`, seu usuario do GitHub e o token gerado.

### Passo 2: Criar o Stack no Portainer
1. No Portainer, acesse seu ambiente -> **Stacks** -> **Add stack**.
2. Defina o nome (ex.: `bot-music-discord`) e selecione **Web editor**.
3. Cole o YAML abaixo:

```yaml
services:
  bot:
    image: ghcr.io/thalisonnunes20/bot-music-discord:latest
    container_name: bot-music-discord
    restart: unless-stopped
    environment:
      - DISCORD_TOKEN=${DISCORD_TOKEN}
      - MUSIC_CHANNEL_ID=${MUSIC_CHANNEL_ID:-0}
      - MEME_CHANNEL_ID=${MEME_CHANNEL_ID:-0}
      - IMAGE_CHANNEL_ID=${IMAGE_CHANNEL_ID:-0}
      - RULE34_USER_ID=${RULE34_USER_ID:-}
      - RULE34_API_KEY=${RULE34_API_KEY:-}
      - YOUTUBE_API_KEY=${YOUTUBE_API_KEY:-}
      - YOUTUBE_CHANNEL_ID=${YOUTUBE_CHANNEL_ID:-}
      - YOUTUBE_NOTIFY_CHANNEL_ID=${YOUTUBE_NOTIFY_CHANNEL_ID:-0}
      - YOUTUBE_LIVE_CHECK_MINUTES=${YOUTUBE_LIVE_CHECK_MINUTES:-15}
      - BOT_ACTIVITY=${BOT_ACTIVITY:-Use o Chat de Comandos}
      - LOG_LEVEL=${LOG_LEVEL:-INFO}
      - YOUTUBE_CACHE_FILE=/app/data/youtube_cache.json
      - YOUTUBE_COOKIES_FILE=/app/data/cookies.txt
      - LOG_FILE=/app/data/bot.log
    volumes:
      - bot_data:/app/data
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"

volumes:
  bot_data:
```

> Nota sobre o volume: o YAML acima usa o volume gerenciado `bot_data` para funcionar direto no Web Editor do Portainer sem erro de caminho relativo. Caso queira acessar `cookies.txt` e `bot.log` facilmente por uma pasta fixa do host (como `/opt/bot-music-discord/data`), substitua `bot_data:/app/data` por `/opt/bot-music-discord/data:/app/data` e remova o bloco `volumes:` do final.

### Passo 3: Preencher as Variaveis de Ambiente no Portainer
Nao e necessario criar nenhum arquivo `.env` no servidor.
1. Logo abaixo do editor YAML, na secao **Environment variables**, clique em **Add an environment variable** (ou **Advanced mode** para colar tudo em bloco).
2. Adicione `DISCORD_TOKEN` e as demais variaveis dos modulos que deseja usar.
3. Clique em **Deploy the stack**.

### Como Atualizar pelo Portainer
- Quando houver codigo novo no repositorio ou voce quiser atualizar a versao do `yt-dlp` (executando manualmente o workflow **Build and Publish Docker Image** na aba **Actions** do GitHub):
  1. Aguarde o workflow concluir no GitHub.
  2. No Portainer, abra o Stack -> clique em **Editor** -> ative **Pull and redeploy** (ou **Update the stack** com **Re-pull image and redeploy** marcado).

---

## Instalacao via Docker Compose (CLI)

Caso prefira subir diretamente por linha de comando no servidor Linux:

```bash
git clone https://github.com/thalisonnunes20/bot-music-discord.git
cd bot-music-discord
cp .env.example .env
nano .env
```

Preencha suas chaves no `.env` e suba o container usando a imagem pronta do GHCR:

```bash
docker compose pull
docker compose up -d
```

Para acompanhar os logs:

```bash
docker compose logs -f
```

Para atualizar para a versao mais recente:

```bash
docker compose pull && docker compose up -d
```

*(Caso queira compilar a imagem localmente em vez de baixar do GHCR, troque `image: ...` por `build: .` no `docker-compose.yml` e execute `docker compose up -d --build`.)*

---

## Execucao Local (Desenvolvimento e Testes)

### Pre-requisitos
- Python 3.12+
- FFmpeg disponivel no `PATH`
- Deno (recomendado) ou Node.js 22+ disponivel no `PATH` (necessario para o `yt-dlp-ejs`)
- Em Linux sem Docker: bibliotecas `libopus0` e `ffmpeg` instaladas (`apt install ffmpeg libopus0`)

### Passo a passo

```bash
git clone https://github.com/thalisonnunes20/bot-music-discord.git
cd bot-music-discord

python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows (PowerShell):
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
```

Edite o `.env` com suas chaves de teste e execute:

```bash
python bot.py
```

---

## Estrutura do Repositorio

```text
.
├── .github/
│   └── workflows/
│       └── docker.yml      # Build e publicacao automatica no GHCR
├── cogs/
│   ├── __init__.py
│   ├── images.py           # Modulo de imagens (Rule34)
│   ├── memes.py            # Modulo de memes (Reddit / meme-api)
│   ├── music.py            # Modulo de musica (yt-dlp + FFmpeg + DAVE)
│   └── youtube.py          # Monitor de videos (RSS) e lives (API v3)
├── .dockerignore
├── .env.example            # Modelo de variaveis de ambiente (sem chaves)
├── .gitignore
├── bot.py                  # Ponto de entrada, intents, logs e carregamento de cogs
├── docker-compose.yml      # Configuracao pronta para Portainer e Docker Compose
├── Dockerfile              # Imagem Python 3.12 + FFmpeg + libopus0 + Deno
├── LICENSE
├── README.md               # Documentacao em ingles
├── README.pt-BR.md         # Documentacao em portugues (Brasil)
└── requirements.txt
```
