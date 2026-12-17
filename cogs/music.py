import asyncio
from collections import deque
import logging
import os
import random
import time
from urllib.parse import urlparse

import discord
from discord import FFmpegPCMAudio
from discord.ext import commands
import yt_dlp

logger = logging.getLogger(__name__)

MUSIC_CHANNEL_ID = int(os.getenv('MUSIC_CHANNEL_ID', 0))

FFMPEG_OPTIONS = {
    'before_options': '-nostdin -loglevel error -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'options': '-vn',
}

REPEAT_LABELS = {
    0: '➡️ Sem repetição',
    1: '🔂 Repetindo esta música',
    2: '🔁 Repetindo fila toda',
}


ALLOWED_MUSIC_DOMAINS = (
    'youtube.com',
    'youtu.be',
    'soundcloud.com',
)


def _is_allowed_music_url(url: str) -> bool:
    """Permite apenas URLs HTTP(S) de plataformas de áudio suportadas (previne SSRF)."""
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        return False
    host = parsed.hostname.lower().rstrip('.')
    return any(host == domain or host.endswith(f'.{domain}') for domain in ALLOWED_MUSIC_DOMAINS)


def _resolve_cookies_file() -> str | None:
    """Retorna o caminho de cookies.txt se existir como arquivo válido."""
    candidates = [
        os.getenv('YOUTUBE_COOKIES_FILE', '').strip(),
        'cookies.txt',
        os.path.join('data', 'cookies.txt'),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _build_ydl_opts(**overrides) -> dict:
    """Monta opções padrão do yt-dlp com runtime JS, EJS e cookies opcionais."""
    opts: dict = {
        'quiet': True,
        'no_warnings': False,
        'logger': logging.getLogger('yt_dlp'),
        'source_address': '0.0.0.0',
        'js_runtimes': {'deno': {}, 'node': {}},
        'remote_components': {'ejs:github'},
    }
    cookies_file = _resolve_cookies_file()
    if cookies_file:
        opts['cookiefile'] = cookies_file
    opts.update(overrides)
    return opts


def _extract_stream_url(info: dict, title: str) -> str:
    """Seleciona a melhor URL de stream de áudio retornada pelo yt-dlp."""
    if not info:
        raise ValueError(f"yt-dlp não retornou informações para '{title}'")

    if info.get('url'):
        return info['url']

    if info.get('requested_formats'):
        for fmt in info['requested_formats']:
            if fmt.get('acodec') not in (None, 'none') and fmt.get('url'):
                return fmt['url']

    formats = info.get('formats') or []
    hls_audio = [
        f for f in formats
        if f.get('url')
        and f.get('vcodec') == 'none'
        and 'm3u8' in (f.get('protocol') or '')
    ]
    if hls_audio:
        best = max(hls_audio, key=lambda f: f.get('abr') or f.get('tbr') or 0)
        return best['url']

    audio_formats = [
        f for f in formats
        if f.get('url') and f.get('acodec') not in (None, 'none')
    ]
    if audio_formats:
        best = max(audio_formats, key=lambda f: f.get('abr') or f.get('tbr') or 0)
        return best['url']

    raise ValueError(f"Nenhuma URL de stream de áudio encontrada para '{title}'")


def _is_playlist_url(url: str) -> bool:
    return 'list=' in url or '/playlist' in url or '/sets/' in url


def _build_entry_url(entry: dict) -> str | None:
    entry_url = entry.get('url', '')
    if entry_url.startswith(('http://', 'https://')):
        return entry_url
    entry_id = entry.get('id')
    if entry_id:
        return f'https://www.youtube.com/watch?v={entry_id}'
    return None


# ─── Modal de Busca ───────────────────────────────────────────────────────────

class MusicSearchModal(discord.ui.Modal, title='Buscar Música'):
    query_input = discord.ui.TextInput(
        label='Nome da música ou Link do YouTube',
        placeholder='Ex: Linkin Park Numb ou https://www.youtube.com/...',
        style=discord.TextStyle.short,
        required=True,
        min_length=1,
        max_length=200,
    )

    def __init__(self, cog: 'Music'):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        query = self.query_input.value.strip()
        await self.cog.process_query(
            guild=interaction.guild,
            author=interaction.user,
            query=query,
            reply=interaction.followup.send,
            is_ephemeral=True,
        )


# ─── Embed do painel ──────────────────────────────────────────────────────────

def build_embed(state: dict) -> discord.Embed:
    current = state.get('current')

    if not current:
        embed = discord.Embed(
            title='🎵 Music Player',
            description=(
                '**Clique na 🔍 Lupa para buscar uma música ou digite o nome/link aqui!**\n\n'
                'Suporta links diretos, playlists e pesquisa por texto com 5 opções.'
            ),
            color=discord.Color.blurple(),
        )
        embed.set_footer(text='Nenhuma música tocando no momento.')
        return embed

    title, url = current
    paused = state.get('paused', False)
    repeat = state.get('repeat', 0)
    volume = state.get('volume', 1.0)
    queue_titles = state.get('queue_titles', [])

    status = '⏸️ Pausado' if paused else '▶️ Tocando agora'
    color = discord.Color.orange() if paused else discord.Color.green()

    embed = discord.Embed(title=status, description=f'**[{title}]({url})**', color=color)
    embed.add_field(name='🔁 Repeat', value=REPEAT_LABELS[repeat], inline=True)
    embed.add_field(name='🔊 Volume', value=f'{int(volume * 100)}%', inline=True)

    if queue_titles:
        preview = '\n'.join(f'`{i + 1}.` {t}' for i, t in enumerate(queue_titles[:5]))
        if len(queue_titles) > 5:
            preview += f'\n_...e mais {len(queue_titles) - 5} música(s)_'
        embed.add_field(name=f'📋 Fila ({len(queue_titles)})', value=preview, inline=False)
    else:
        embed.add_field(name='📋 Fila', value='Vazia', inline=False)

    embed.set_footer(text='Use os botões abaixo para controlar o player.')
    return embed


# ─── Painel de botões ─────────────────────────────────────────────────────────

class MusicView(discord.ui.View):
    def __init__(self, cog: 'Music', paused: bool = False):
        super().__init__(timeout=None)
        self.cog = cog
        self.btn_pause.emoji = '▶️' if paused else '⏸️'

    # ── Linha 1: Controles de reprodução ──────────────────────────────────────

    @discord.ui.button(emoji='⏮️', style=discord.ButtonStyle.secondary, custom_id='music:prev', row=0)
    async def btn_prev(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        history = state.get('history', deque())
        if history:
            prev = history.pop()
            if state['current']:
                state['queues'].insert(0, state['current'])
                state['queue_titles'].insert(0, state['current'][0])
            state['queues'].insert(0, prev)
            state['queue_titles'].insert(0, prev[0])
            vc = interaction.guild.voice_client
            if vc and (vc.is_playing() or vc.is_paused()):
                state['force_skip'] = True
                vc.stop()
        await self.cog.update_panel(interaction.guild)

    @discord.ui.button(emoji='⏸️', style=discord.ButtonStyle.primary, custom_id='music:pause', row=0)
    async def btn_pause(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        vc = interaction.guild.voice_client
        if vc:
            if vc.is_playing():
                vc.pause()
                state['paused'] = True
                button.emoji = '▶️'
            elif vc.is_paused():
                vc.resume()
                state['paused'] = False
                button.emoji = '⏸️'
        await self.cog.update_panel(interaction.guild)

    @discord.ui.button(emoji='⏭️', style=discord.ButtonStyle.secondary, custom_id='music:skip', row=0)
    async def btn_skip(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        vc = interaction.guild.voice_client
        if vc and (vc.is_playing() or vc.is_paused()):
            state['force_skip'] = True
            vc.stop()
        await self.cog.update_panel(interaction.guild)

    @discord.ui.button(emoji='⏹️', style=discord.ButtonStyle.danger, custom_id='music:stop', row=0)
    async def btn_stop(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        state['queues'] = []
        state['queue_titles'] = []
        state['original_queues'] = []
        state['current'] = None
        state['paused'] = False
        state['repeat'] = 0
        state['history'] = deque(maxlen=10)
        vc = interaction.guild.voice_client
        if vc:
            if vc.is_playing() or vc.is_paused():
                vc.stop()
            await vc.disconnect()
        await self.cog.update_panel(interaction.guild)

    # ── Linha 2: Extras ───────────────────────────────────────────────────────

    @discord.ui.button(emoji='🔍', style=discord.ButtonStyle.success, custom_id='music:search', row=1)
    async def btn_search(self, interaction: discord.Interaction, _):
        await interaction.response.send_modal(MusicSearchModal(self.cog))

    @discord.ui.button(emoji='🔀', style=discord.ButtonStyle.secondary, custom_id='music:shuffle', row=1)
    async def btn_shuffle(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        combined = list(zip(state['queues'], state['queue_titles']))
        random.shuffle(combined)
        if combined:
            q, qt = zip(*combined)
            state['queues'], state['queue_titles'] = list(q), list(qt)
        await self.cog.update_panel(interaction.guild)

    @discord.ui.button(emoji='🔁', style=discord.ButtonStyle.secondary, custom_id='music:repeat', row=1)
    async def btn_repeat(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        new_mode = (state.get('repeat', 0) + 1) % 3
        state['repeat'] = new_mode
        if new_mode == 2 and not state.get('original_queues'):
            state['original_queues'] = []
            if state['current']:
                state['original_queues'].append(state['current'])
            state['original_queues'].extend(state['queues'])
        await self.cog.update_panel(interaction.guild)

    @discord.ui.button(emoji='🔉', style=discord.ButtonStyle.secondary, custom_id='music:vol_down', row=1)
    async def btn_vol_down(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        state['volume'] = max(0.1, round(state['volume'] - 0.1, 1))
        vc = interaction.guild.voice_client
        if vc and vc.source:
            vc.source.volume = state['volume']
        await self.cog.update_panel(interaction.guild)

    @discord.ui.button(emoji='🔊', style=discord.ButtonStyle.secondary, custom_id='music:vol_up', row=1)
    async def btn_vol_up(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        state['volume'] = min(2.0, round(state['volume'] + 0.1, 1))
        vc = interaction.guild.voice_client
        if vc and vc.source:
            vc.source.volume = state['volume']
        await self.cog.update_panel(interaction.guild)


# ─── Select de resultados de busca ────────────────────────────────────────────

class SearchSelect(discord.ui.Select):
    def __init__(self, results: list, cog: 'Music', guild: discord.Guild, is_ephemeral: bool):
        self.cog = cog
        self.guild = guild
        self.is_ephemeral = is_ephemeral
        self.results = results[:5]
        options = [
            discord.SelectOption(label=r['title'][:100], value=str(i))
            for i, r in enumerate(self.results)
        ]
        super().__init__(placeholder='Selecione uma música...', options=options)

    async def callback(self, interaction: discord.Interaction):
        member = interaction.user
        if not isinstance(member, discord.Member) or not member.voice or not member.voice.channel:
            await interaction.response.send_message('⚠️ Entre em um canal de voz primeiro!', ephemeral=True)
            return

        selected = self.results[int(self.values[0])]

        if self.is_ephemeral:
            await interaction.response.edit_message(
                content=f'✅ Adicionado: **{selected["title"]}**',
                view=None,
            )
        else:
            await interaction.response.defer()
            try:
                await interaction.message.delete()
            except Exception as e:
                logger.debug(f'Não foi possível apagar mensagem de seleção: {e}')

        vc = await self.cog.ensure_voice(self.guild, member.voice.channel)
        state = self.cog.get_state(self.guild.id)
        state['queues'].append((selected['title'], selected['url']))
        state['queue_titles'].append(selected['title'])

        if not vc.is_playing() and not vc.is_paused():
            await self.cog.play_next(self.guild)
        else:
            await self.cog.update_panel(self.guild)


class SearchView(discord.ui.View):
    def __init__(self, results: list, cog: 'Music', guild: discord.Guild, is_ephemeral: bool):
        super().__init__(timeout=30)
        self.add_item(SearchSelect(results, cog, guild, is_ephemeral))

    async def on_timeout(self):
        self.stop()


# ─── Cog principal ────────────────────────────────────────────────────────────

class Music(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._states: dict[int, dict] = {}
        self._panel_messages: dict[int, discord.Message] = {}

    def get_state(self, guild_id: int) -> dict:
        if guild_id not in self._states:
            self._states[guild_id] = {
                'queues': [],
                'queue_titles': [],
                'original_queues': [],
                'current': None,
                'paused': False,
                'repeat': 0,
                'volume': 1.0,
                'history': deque(maxlen=10),
                'force_skip': False,
            }
        return self._states[guild_id]

    async def ensure_voice(
        self, guild: discord.Guild, voice_channel: discord.VoiceChannel
    ) -> discord.VoiceClient:
        vc = guild.voice_client
        if not vc:
            vc = await voice_channel.connect()
        elif vc.channel != voice_channel:
            await vc.move_to(voice_channel)
        return vc

    async def get_or_create_panel(self, guild: discord.Guild) -> discord.Message | None:
        channel = guild.get_channel(MUSIC_CHANNEL_ID)
        if not channel:
            return None

        state = self.get_state(guild.id)
        view = MusicView(self, paused=state.get('paused', False))

        if guild.id in self._panel_messages:
            try:
                msg = self._panel_messages[guild.id]
                await msg.edit(embed=build_embed(state), view=view)
                return msg
            except discord.NotFound:
                pass
            except Exception as e:
                logger.warning(f'Erro ao editar painel existente em {guild.name}: {e}')

        async for old_msg in channel.history(limit=20):
            if old_msg.author == self.bot.user:
                try:
                    await old_msg.delete()
                except Exception as e:
                    logger.debug(f'Erro ao limpar mensagem antiga do painel: {e}')

        msg = await channel.send(embed=build_embed(state), view=view)
        self._panel_messages[guild.id] = msg
        return msg

    async def update_panel(self, guild: discord.Guild):
        state = self.get_state(guild.id)
        view = MusicView(self, paused=state.get('paused', False))
        try:
            msg = self._panel_messages.get(guild.id)
            if msg:
                await msg.edit(embed=build_embed(state), view=view)
            else:
                await self.get_or_create_panel(guild)
        except discord.NotFound:
            await self.get_or_create_panel(guild)
        except Exception as e:
            logger.error(f'Erro ao atualizar painel: {e}')

    async def play_next(self, guild: discord.Guild):
        state = self.get_state(guild.id)
        vc = guild.voice_client
        if not vc or not vc.is_connected():
            state['current'] = None
            state['paused'] = False
            await self.update_panel(guild)
            return

        force_skip = state.pop('force_skip', False)
        if not force_skip and state['repeat'] == 1 and state['current']:
            await self._play_track(guild, state['current'][1], state['current'][0])
            return

        if state['repeat'] == 2 and not state['queues'] and state['original_queues']:
            state['queues'] = list(state['original_queues'])
            state['queue_titles'] = [s[0] for s in state['original_queues']]

        if not state['queues']:
            state['current'] = None
            state['paused'] = False
            await self.update_panel(guild)
            if vc.is_connected():
                await vc.disconnect()
            return

        title, url = state['queues'].pop(0)
        state['queue_titles'].pop(0)
        if state['current']:
            state['history'].append(state['current'])
        state['current'] = (title, url)
        state['paused'] = False

        if state['repeat'] == 2 and not state.get('original_queues'):
            state['original_queues'] = [state['current']] + list(state['queues'])

        await self._play_track(guild, url, title)

    async def _play_track(self, guild: discord.Guild, url: str, title: str):
        state = self.get_state(guild.id)
        vc = guild.voice_client
        if not vc:
            return

        loop = asyncio.get_running_loop()
        stream_opts = _build_ydl_opts(
            format='bestaudio[protocol*=m3u8]/bestaudio/best',
            noplaylist=True,
            extract_flat=False,
            ignoreerrors=False,
        )

        try:
            def _extract():
                with yt_dlp.YoutubeDL(stream_opts) as ydl:
                    return ydl.extract_info(url, download=False)

            info = await loop.run_in_executor(None, _extract)
            stream_url = _extract_stream_url(info, title)
        except Exception as e:
            logger.error(f"Erro ao carregar stream de '{title}': {e}", exc_info=True)
            channel = guild.get_channel(MUSIC_CHANNEL_ID)
            if channel:
                await channel.send(f'❌ Erro ao carregar **{title}**, pulando...', delete_after=6)
            await self.play_next(guild)
            return

        conn = getattr(vc, '_connection', None)
        dave_session = getattr(conn, 'dave_session', None)
        logger.info(
            f"▶️ Tocando '{title}' (id={info.get('id')}, format={info.get('format_id')}, "
            f"protocol={info.get('protocol')}, mode={getattr(conn, 'mode', None)}, "
            f"dave_v={getattr(conn, 'dave_protocol_version', None)}, "
            f"dave_ready={getattr(dave_session, 'ready', None)}, "
            f"can_encrypt={getattr(conn, 'can_encrypt', None)})"
        )
        source = FFmpegPCMAudio(stream_url, **FFMPEG_OPTIONS)
        source = discord.PCMVolumeTransformer(source, volume=state['volume'])
        started_at = time.monotonic()

        def after_playing(error):
            elapsed = time.monotonic() - started_at
            if error:
                logger.error(f"Erro durante reprodução de '{title}' ({elapsed:.1f}s): {error}")
            elif elapsed < 2.0 and not state.get('force_skip'):
                logger.warning(
                    f"⚠️ Reprodução de '{title}' encerrou muito rápido ({elapsed:.2f}s) — possível falha no stream/FFmpeg."
                )
            else:
                logger.info(f"⏹️ Finalizou '{title}' após {elapsed:.1f}s")
            asyncio.run_coroutine_threadsafe(self.play_next(guild), self.bot.loop)

        if vc.is_playing() or vc.is_paused():
            vc.stop()
        vc.play(source, after=after_playing)
        await self.update_panel(guild)

    async def search_youtube(self, query: str, max_results: int = 5) -> list[dict]:
        loop = asyncio.get_running_loop()
        search_opts = _build_ydl_opts(
            extract_flat=True,
            default_search='ytsearch',
            noplaylist=True,
        )

        def _search():
            with yt_dlp.YoutubeDL(search_opts) as ydl:
                return ydl.extract_info(f'ytsearch{max_results}:{query}', download=False)

        info = await loop.run_in_executor(None, _search)
        results = []
        for entry in (info or {}).get('entries', []) or []:
            if not entry:
                continue
            url = _build_entry_url(entry)
            if url:
                results.append({'url': url, 'title': entry.get('title', 'Sem título')})
        return results

    async def process_query(
        self,
        guild: discord.Guild,
        author: discord.Member | discord.User,
        query: str,
        reply,
        is_ephemeral: bool,
    ):
        if not query:
            return

        logger.info(f'🎵 Pedido recebido de {author}: {query}')

        if not isinstance(author, discord.Member) or not author.voice or not author.voice.channel:
            if is_ephemeral:
                await reply('⚠️ Entre em um canal de voz primeiro!', ephemeral=True)
            else:
                await reply('⚠️ Entre em um canal de voz primeiro!', delete_after=6)
            return

        state = self.get_state(guild.id)
        loop = asyncio.get_running_loop()

        # ── Link direto (toca direto, sem perguntar) ─────────────────────────
        if query.startswith(('http://', 'https://')):
            if not _is_allowed_music_url(query):
                msg = '⚠️ Apenas links do YouTube e SoundCloud são suportados.'
                await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=6))
                return
            try:
                vc = await self.ensure_voice(guild, author.voice.channel)
            except Exception as e:
                logger.error(f'Erro ao conectar no canal de voz: {e}', exc_info=True)
                msg = '❌ Não consegui conectar ao canal de voz.'
                await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=6))
                return

            if _is_playlist_url(query):
                try:
                    playlist_opts = _build_ydl_opts(
                        extract_flat='in_playlist',
                        noplaylist=False,
                        ignoreerrors=True,
                    )
                    def _extract_playlist():
                        with yt_dlp.YoutubeDL(playlist_opts) as ydl:
                            return ydl.extract_info(query, download=False)

                    info = await loop.run_in_executor(None, _extract_playlist)
                    entries = [e for e in ((info or {}).get('entries') or []) if e]
                    if not entries:
                        msg = '❌ Playlist vazia ou inacessível.'
                        await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=8))
                        return

                    added = 0
                    for entry in entries:
                        entry_url = _build_entry_url(entry)
                        if not entry_url:
                            continue
                        entry_title = entry.get('title') or 'Sem título'
                        state['queues'].append((entry_title, entry_url))
                        state['queue_titles'].append(entry_title)
                        added += 1

                    if added == 0:
                        msg = '❌ Nenhuma música válida encontrada na playlist.'
                        await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=8))
                        return

                    playlist_title = (info or {}).get('title') or 'Playlist'
                    msg = f'✅ **{added}** músicas de **{playlist_title}** adicionadas à fila!'
                    await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=8))
                except Exception as e:
                    logger.error(f'Erro ao carregar playlist: {e}', exc_info=True)
                    msg = '❌ Erro ao carregar playlist.'
                    await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=8))
                    return
            else:
                try:
                    info_opts = _build_ydl_opts(
                        noplaylist=True,
                        extract_flat=True,
                        ignoreerrors=False,
                    )
                    def _extract_single():
                        with yt_dlp.YoutubeDL(info_opts) as ydl:
                            return ydl.extract_info(query, download=False)

                    info = await loop.run_in_executor(None, _extract_single)
                    title = (info or {}).get('title') or query
                    state['queues'].append((title, query))
                    state['queue_titles'].append(title)
                    msg = f'✅ Adicionado: **{title}**'
                    await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=6))
                except Exception as e:
                    logger.error(f'Erro ao processar URL {query}: {e}', exc_info=True)
                    msg = '❌ Erro ao obter informações do link. Verifique a URL ou tente novamente.'
                    await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=8))
                    return

            if not vc.is_playing() and not vc.is_paused():
                await self.play_next(guild)
            else:
                await self.update_panel(guild)
            return

        # ── Pesquisa por texto (mostra sempre as 5 opções) ────────────────────
        try:
            results = await self.search_youtube(query, max_results=5)
        except Exception as e:
            logger.error(f"Erro ao buscar '{query}': {e}", exc_info=True)
            msg = '❌ Erro ao buscar no YouTube. Tente novamente.'
            await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=8))
            return

        if not results:
            msg = '❌ Nenhum resultado encontrado.'
            await (reply(msg, ephemeral=True) if is_ephemeral else reply(msg, delete_after=8))
            return

        view = SearchView(results, self, guild, is_ephemeral=is_ephemeral)
        prompt = f'🔍 Resultados para **{query}** — selecione uma música:'
        if is_ephemeral:
            await reply(prompt, view=view, ephemeral=True)
        else:
            await reply(prompt, view=view, delete_after=35)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        if message.channel.id != MUSIC_CHANNEL_ID:
            return

        query = message.content.strip()
        try:
            await message.delete()
        except Exception as e:
            logger.debug(f'Não foi possível apagar mensagem no canal de música: {e}')

        if not query:
            return

        logger.info(f'🎵 Pedido recebido de {author}: {query}')

        await self.get_or_create_panel(message.guild)

        async def _channel_reply(content: str, view=None, delete_after: float = 6):
            kwargs = {'delete_after': delete_after}
            if view is not None:
                kwargs['view'] = view
            await message.channel.send(content, **kwargs)

        await self.process_query(
            guild=message.guild,
            author=message.author,
            query=query,
            reply=_channel_reply,
            is_ephemeral=False,
        )

    @commands.Cog.listener()
    async def on_ready(self):
        await self.bot.wait_until_ready()
        for guild in self.bot.guilds:
            try:
                await self.get_or_create_panel(guild)
            except Exception as e:
                logger.warning(f'Painel de música não iniciado em {guild.name}: {e}')


async def setup(bot: commands.Bot):
    cog = Music(bot)
    await bot.add_cog(cog)
    bot.add_view(MusicView(cog))
