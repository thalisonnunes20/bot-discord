import discord
from discord.ext import commands, tasks
import aiohttp
import logging
import os
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

# ── Variáveis de ambiente ──────────────────────────────────────────────────────
YOUTUBE_API_KEY         = os.getenv('YOUTUBE_API_KEY', '')
YOUTUBE_CHANNEL_ID      = os.getenv('YOUTUBE_CHANNEL_ID', '')
YOUTUBE_NOTIFY_CHANNEL  = int(os.getenv('YOUTUBE_NOTIFY_CHANNEL_ID', 0))

YOUTUBE_LIVE_CHECK_MINUTES = max(1, int(os.getenv('YOUTUBE_LIVE_CHECK_MINUTES', 15)))

# ── Constantes ─────────────────────────────────────────────────────────────────
CACHE_FILE   = os.getenv('YOUTUBE_CACHE_FILE', 'youtube_cache.json')
RSS_URL      = 'https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}'
YT_LIVE_API  = 'https://www.googleapis.com/youtube/v3/search'
YT_COLOR     = 0xFF0000   # YouTube vermelho
YT_ICON      = 'https://www.gstatic.com/youtube/img/branding/favicon/favicon_144x144.png'

# Namespaces do feed RSS do YouTube
NS = {
    'atom'  : 'http://www.w3.org/2005/Atom',
    'yt'    : 'http://www.youtube.com/xml/schemas/2015',
    'media' : 'http://search.yahoo.com/mrss/',
}


class YouTube(commands.Cog):
    """Monitora o canal do YouTube e envia notificações no Discord."""

    def __init__(self, bot: commands.Bot):
        self.bot             = bot
        self.cache           = self._load_cache()
        self._live_id        = None   # video_id da live atual (já notificada)
        self._first_run      = not bool(self.cache.get('last_video_id'))
        self._next_live_at   = datetime.min.replace(tzinfo=timezone.utc)
        self.monitor.start()

    # ── Ciclo de vida ──────────────────────────────────────────────────────────

    def cog_unload(self):
        self.monitor.cancel()

    # ── Persistência ──────────────────────────────────────────────────────────

    def _load_cache(self) -> dict:
        if os.path.exists(CACHE_FILE):
            try:
                with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return {'last_video_id': None}

    def _save_cache(self):
        try:
            cache_dir = os.path.dirname(CACHE_FILE)
            if cache_dir:
                os.makedirs(cache_dir, exist_ok=True)
            with open(CACHE_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.cache, f, indent=2)
        except Exception as e:
            logger.error(f'[YouTube] Falha ao salvar cache: {e}')

    # ── Loop principal ─────────────────────────────────────────────────────────

    @tasks.loop(minutes=3)
    async def monitor(self):
        """Roda a cada 3 minutos: verifica live e vídeos novos."""
        await self._check_live()
        await self._check_videos()

    @monitor.before_loop
    async def before_monitor(self):
        await self.bot.wait_until_ready()
        logger.info('[YouTube] Monitor iniciado.')

    @monitor.error
    async def monitor_error(self, error):
        logger.error(f'[YouTube] Erro no loop: {error}')

    # ── Verificação de live ────────────────────────────────────────────────────

    async def _check_live(self):
        if not YOUTUBE_API_KEY or not YOUTUBE_CHANNEL_ID:
            return

        now = datetime.now(timezone.utc)
        if now < self._next_live_at:
            return

        params = {
            'part'      : 'snippet',
            'channelId' : YOUTUBE_CHANNEL_ID,
            'eventType' : 'live',
            'type'      : 'video',
            'key'       : YOUTUBE_API_KEY,
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(YT_LIVE_API, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status in (403, 429):
                        self._next_live_at = now + timedelta(minutes=60)
                        logger.warning(
                            f'[YouTube] API retornou status {resp.status}. Pausando verificação de live por 60 min.'
                        )
                        return
                    if resp.status != 200:
                        self._next_live_at = now + timedelta(minutes=YOUTUBE_LIVE_CHECK_MINUTES)
                        logger.warning(f'[YouTube] API retornou status {resp.status}')
                        return
                    data = await resp.json()

            self._next_live_at = now + timedelta(minutes=YOUTUBE_LIVE_CHECK_MINUTES)
            items = data.get('items', [])

            if items:
                item     = items[0]
                video_id = item['id']['videoId']

                # Só notifica se for uma live nova (não notificada ainda)
                if video_id != self._live_id:
                    self._live_id = video_id
                    await self._send_live_embed(item)
            else:
                # Live encerrada → reseta para detectar a próxima
                if self._live_id:
                    logger.info('[YouTube] Live encerrada. Aguardando próxima.')
                self._live_id = None

        except Exception as e:
            msg = str(e)
            if YOUTUBE_API_KEY:
                msg = msg.replace(YOUTUBE_API_KEY, '[REDACTED]')
            logger.error(f'[YouTube] Erro ao verificar live: {type(e).__name__}: {msg}')

    # ── Verificação de vídeos novos ────────────────────────────────────────────

    async def _check_videos(self):
        if not YOUTUBE_CHANNEL_ID:
            return

        rss = RSS_URL.format(channel_id=YOUTUBE_CHANNEL_ID)

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(rss, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status != 200:
                        return
                    content = await resp.text()

            root    = ET.fromstring(content)
            entries = root.findall('atom:entry', NS)

            if not entries:
                return

            latest   = entries[0]
            video_id = latest.find('yt:videoId', NS).text

            # Primeira execução: salva o vídeo atual sem notificar
            if self._first_run:
                self._first_run = False
                if not self.cache.get('last_video_id'):
                    self.cache['last_video_id'] = video_id
                    self._save_cache()
                    logger.info(f'[YouTube] Primeiro boot. Vídeo base: {video_id}')
                return

            # Sem vídeo novo
            if video_id == self.cache.get('last_video_id'):
                return

            # Vídeo novo encontrado!
            self.cache['last_video_id'] = video_id
            self._save_cache()

            title        = latest.find('atom:title', NS).text
            link         = latest.find('atom:link', NS).get('href')
            published    = latest.find('atom:published', NS).text
            channel_name = root.find('atom:title', NS).text
            thumbnail    = f'https://img.youtube.com/vi/{video_id}/maxresdefault.jpg'

            await self._send_video_embed(title, link, thumbnail, channel_name, published)

        except Exception as e:
            logger.error(f'[YouTube] Erro ao verificar vídeos: {e}')

    # ── Embeds ─────────────────────────────────────────────────────────────────

    async def _get_notify_channel(self) -> discord.TextChannel | None:
        channel = self.bot.get_channel(YOUTUBE_NOTIFY_CHANNEL)
        if not channel:
            logger.warning('[YouTube] Canal de notificação não encontrado. Verifique YOUTUBE_NOTIFY_CHANNEL_ID no .env')
        return channel

    async def _send_live_embed(self, item: dict):
        channel = await self._get_notify_channel()
        if not channel:
            return

        snippet      = item['snippet']
        video_id     = item['id']['videoId']
        title        = snippet['title']
        channel_name = snippet['channelTitle']
        description  = snippet.get('description', '')[:200] or 'Vem assistir a live!'
        thumbnail    = (
            snippet['thumbnails'].get('maxres')
            or snippet['thumbnails'].get('high')
            or snippet['thumbnails'].get('medium', {})
        ).get('url', '')
        live_url = f'https://www.youtube.com/watch?v={video_id}'

        embed = discord.Embed(
            title       = f'🔴  {title}',
            url         = live_url,
            description = (
                f'> {description}\n\n'
                f'━━━━━━━━━━━━━━━━━━━━━━\n'
                f'📺  **[Clique aqui para entrar na live]({live_url})**\n'
                f'━━━━━━━━━━━━━━━━━━━━━━'
            ),
            color       = YT_COLOR,
            timestamp   = datetime.now(timezone.utc),
        )
        embed.set_author(name=f'{channel_name} está ao vivo!', icon_url=YT_ICON)
        embed.set_image(url=thumbnail)
        embed.set_footer(text='YouTube Live • Notificação automática', icon_url=YT_ICON)

        await channel.send(
            content = '@everyone\n🔴 **LIVE NO AR AGORA!** Corre que começou!',
            embed   = embed,
        )
        logger.info(f'[YouTube] Notificação de live enviada: {title}')

    async def _send_video_embed(
        self,
        title: str,
        link: str,
        thumbnail: str,
        channel_name: str,
        published: str,
    ):
        channel = await self._get_notify_channel()
        if not channel:
            return

        # Formata data de publicação
        try:
            dt = datetime.fromisoformat(published.replace('Z', '+00:00'))
        except Exception:
            dt = datetime.now(timezone.utc)

        embed = discord.Embed(
            title       = f'🎬  {title}',
            url         = link,
            description = (
                f'━━━━━━━━━━━━━━━━━━━━━━\n'
                f'▶️  **[Assistir agora]({link})**\n'
                f'━━━━━━━━━━━━━━━━━━━━━━'
            ),
            color       = YT_COLOR,
            timestamp   = dt,
        )
        embed.set_author(name=f'Novo vídeo de {channel_name}', icon_url=YT_ICON)
        embed.set_image(url=thumbnail)
        embed.set_footer(text='YouTube • Notificação automática', icon_url=YT_ICON)

        await channel.send(
            content = '@everyone\n🎬 **VÍDEO NOVO NO CANAL!** Vai lá dar uma olhada!',
            embed   = embed,
        )
        logger.info(f'[YouTube] Notificação de vídeo enviada: {title}')


# ── Setup ──────────────────────────────────────────────────────────────────────

async def setup(bot: commands.Bot):
    await bot.add_cog(YouTube(bot))
