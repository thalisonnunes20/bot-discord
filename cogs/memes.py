import discord
from discord.ext import commands
import aiohttp
import logging
import os
import random
from collections import deque

MEME_CHANNEL_ID = int(os.getenv('MEME_CHANNEL_ID', 0))

# ─── Subreddits PT-BR (padrão) ────────────────────────────────────────────────
SUBREDDITS_PTBR = [
    'brasil',
    'eu_nvr',
    'HUEstation',
    'desabafos',
    'PergunteReddit',
    'farialimabets',
    'BrasilSimulator',
    'chilelibre',        # latino em geral
    'suddenlycaralho',
    'tiodopave',
    'investimentos',
    'brasilball',
    'LatinoPeopleTwitter',
]

# ─── Subreddits EN (variedade extra) ─────────────────────────────────────────
SUBREDDITS_EN = [
    'memes',
    'dankmemes',
    'me_irl',
    'shitposting',
    'AdviceAnimals',
    'terriblefacebookmemes',
    'comedyheaven',
    'cursedcomments',
    'Unexpected',
    'facepalm',
    'oddlyspecific',
    'Showerthoughts',
    'PrequelMemes',
    'SequelMemes',
    'lotrmemes',
    'interestingasfuck',
    'Damnthatsinteresting',
    'whenthe',
]

# Todos juntos para o select (PT-BR primeiro)
ALL_SUBREDDITS = SUBREDDITS_PTBR + SUBREDDITS_EN

# Quantidade máxima de URLs já vistas por guild (anti-repetição)
SEEN_MAX = 200


# ─── Painel de botões ─────────────────────────────────────────────────────────

class MemeView(discord.ui.View):
    def __init__(self, cog: 'Memes'):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label='🎲 Novo Meme',
        style=discord.ButtonStyle.primary,
        custom_id='meme:next',
        row=0
    )
    async def btn_novo(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        await self.cog.post_meme(interaction.guild)

    @discord.ui.button(
        label='🇧🇷 BR Aleatório',
        style=discord.ButtonStyle.success,
        custom_id='meme:ptbr',
        row=0
    )
    async def btn_ptbr(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        state['subreddit'] = random.choice(SUBREDDITS_PTBR)
        await self.cog.post_meme(interaction.guild)

    @discord.ui.button(
        label='🔀 Trocar Subreddit',
        style=discord.ButtonStyle.secondary,
        custom_id='meme:subreddit',
        row=0
    )
    async def btn_subreddit(self, interaction: discord.Interaction, _):
        await interaction.response.send_message(
            '📋 Escolha um subreddit:',
            view=SubredditView(self.cog, interaction.guild),
            ephemeral=True
        )

    @discord.ui.button(
        label='👍 Like',
        style=discord.ButtonStyle.success,
        custom_id='meme:like',
        row=1
    )
    async def btn_like(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        state['likes'] = state.get('likes', 0) + 1
        await self.cog.update_panel(interaction.guild)

    @discord.ui.button(
        label='👎 Cringe',
        style=discord.ButtonStyle.danger,
        custom_id='meme:dislike',
        row=1
    )
    async def btn_dislike(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        state['dislikes'] = state.get('dislikes', 0) + 1
        await self.cog.update_panel(interaction.guild)

    @discord.ui.button(
        label='🔃 Limpar Histórico',
        style=discord.ButtonStyle.secondary,
        custom_id='meme:clear_seen',
        row=1
    )
    async def btn_clear(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        state = self.cog.get_state(interaction.guild_id)
        state['seen_urls'] = deque(maxlen=SEEN_MAX)
        await interaction.followup.send(
            '🔃 Histórico de memes limpo! Você verá memes novos agora.',
            ephemeral=True
        )


# ─── Select de subreddits (dividido em 2 páginas pois há mais de 25) ─────────

class SubredditSelectPTBR(discord.ui.Select):
    def __init__(self, cog: 'Memes', guild: discord.Guild):
        self.cog = cog
        self.guild = guild
        options = [
            discord.SelectOption(label=f'🇧🇷 r/{sub}', value=sub, description='PT-BR')
            for sub in SUBREDDITS_PTBR[:25]
        ]
        super().__init__(placeholder='🇧🇷 Subreddits PT-BR...', options=options)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        state = self.cog.get_state(self.guild.id)
        state['subreddit'] = self.values[0]
        await interaction.followup.send(
            f'✅ Subreddit alterado para **r/{self.values[0]}**! Clique em 🎲 Novo Meme.',
            ephemeral=True
        )


class SubredditSelectEN(discord.ui.Select):
    def __init__(self, cog: 'Memes', guild: discord.Guild):
        self.cog = cog
        self.guild = guild
        options = [
            discord.SelectOption(label=f'🌎 r/{sub}', value=sub, description='EN')
            for sub in SUBREDDITS_EN[:25]
        ]
        super().__init__(placeholder='🌎 Subreddits EN...', options=options)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        state = self.cog.get_state(self.guild.id)
        state['subreddit'] = self.values[0]
        await interaction.followup.send(
            f'✅ Subreddit alterado para **r/{self.values[0]}**! Clique em 🎲 Novo Meme.',
            ephemeral=True
        )


class SubredditView(discord.ui.View):
    def __init__(self, cog, guild):
        super().__init__(timeout=30)
        self.add_item(SubredditSelectPTBR(cog, guild))
        self.add_item(SubredditSelectEN(cog, guild))


# ─── Embed do painel ──────────────────────────────────────────────────────────

def build_embed(state: dict) -> discord.Embed:
    meme = state.get('current_meme')
    subreddit = state.get('subreddit', 'brasil')
    likes = state.get('likes', 0)
    dislikes = state.get('dislikes', 0)
    is_ptbr = subreddit in SUBREDDITS_PTBR
    flag = '🇧🇷' if is_ptbr else '🌎'

    if not meme:
        embed = discord.Embed(
            title='😂 Meme Player',
            description=(
                'Use os botões abaixo para buscar memes!\n\n'
                '🎲 **Novo Meme** — meme do subreddit atual\n'
                '🇧🇷 **BR Aleatório** — força um subreddit PT-BR\n'
                '🔀 **Trocar Subreddit** — escolhe manualmente'
            ),
            color=discord.Color.yellow()
        )
        embed.set_footer(text=f'Subreddit atual: {flag} r/{subreddit}')
        return embed

    embed = discord.Embed(
        title=meme.get('title', 'Meme')[:256],
        url=meme.get('postLink', ''),
        color=discord.Color.green() if is_ptbr else discord.Color.orange()
    )
    embed.set_image(url=meme.get('url', ''))
    embed.add_field(name='👍 Like', value=str(likes), inline=True)
    embed.add_field(name='👎 Cringe', value=str(dislikes), inline=True)
    embed.add_field(name='📌 Subreddit', value=f"{flag} r/{meme.get('subreddit', subreddit)}", inline=True)
    embed.set_footer(text=f'👤 u/{meme.get("author", "?")} • {meme.get("ups", 0)} upvotes')
    return embed


# ─── Cog principal ────────────────────────────────────────────────────────────

class Memes(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._states: dict[int, dict] = {}
        self._panel_messages: dict[int, discord.Message] = {}
        self._session: aiohttp.ClientSession | None = None

    def get_state(self, guild_id: int) -> dict:
        if guild_id not in self._states:
            self._states[guild_id] = {
                'current_meme': None,
                'subreddit': random.choice(SUBREDDITS_PTBR),  # padrão: PT-BR
                'likes': 0,
                'dislikes': 0,
                'seen_urls': deque(maxlen=SEEN_MAX),  # anti-repetição
            }
        return self._states[guild_id]

    async def get_session(self) -> aiohttp.ClientSession:
        if not self._session or self._session.closed:
            self._session = aiohttp.ClientSession(headers={
                'User-Agent': 'Mozilla/5.0 (compatible; DiscordMemeBot/2.0)'
            })
        return self._session

    # ── Busca de memes ────────────────────────────────────────────────────────

    async def fetch_meme_reddit(self, subreddit: str, seen: deque) -> dict | None:
        """Pega meme direto da API JSON do Reddit, evitando repetições."""
        session = await self.get_session()
        try:
            # Alterna entre hot, top (semana) e rising para mais variedade
            sort = random.choice(['hot', 'top', 'rising'])
            params = {'limit': 100, 't': 'week'} if sort == 'top' else {'limit': 100}
            url = f'https://www.reddit.com/r/{subreddit}/{sort}.json'

            async with session.get(url, params=params) as resp:
                if resp.status != 200:
                    logging.warning(f'Reddit retornou {resp.status} para r/{subreddit}')
                    return None
                data = await resp.json()

            posts = data.get('data', {}).get('children', [])

            # Filtra: apenas imagens, sem NSFW, sem vídeos, não vistos
            image_posts = [
                p['data'] for p in posts
                if not p['data'].get('is_video', True)
                and p['data'].get('url', '').endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp'))
                and not p['data'].get('over_18', False)
                and p['data'].get('url') not in seen
            ]

            if not image_posts:
                # Se todos já foram vistos, ignora o filtro de "seen"
                image_posts = [
                    p['data'] for p in posts
                    if not p['data'].get('is_video', True)
                    and p['data'].get('url', '').endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp'))
                    and not p['data'].get('over_18', False)
                ]

            if not image_posts:
                return None

            post = random.choice(image_posts)
            return {
                'title': post.get('title', ''),
                'url': post.get('url', ''),
                'author': post.get('author', '?'),
                'subreddit': post.get('subreddit', subreddit),
                'postLink': f"https://reddit.com{post.get('permalink', '')}",
                'ups': post.get('ups', 0),
            }
        except Exception as e:
            logging.error(f'Erro ao buscar meme do Reddit r/{subreddit}: {e}')
            return None

    async def fetch_meme_api(self, subreddit: str, seen: deque) -> dict | None:
        """Fallback: usa meme-api.com."""
        session = await self.get_session()
        try:
            # Tenta até 5 vezes para pegar um não visto
            for _ in range(5):
                url = f'https://meme-api.com/gimme/{subreddit}'
                async with session.get(url) as resp:
                    if resp.status != 200:
                        return None
                    data = await resp.json()
                if data.get('nsfw', False):
                    continue
                if data.get('url') in seen:
                    continue
                return data
            return None
        except Exception as e:
            logging.error(f'Erro ao buscar meme da API para r/{subreddit}: {e}')
            return None

    async def fetch_meme(self, subreddit: str, seen: deque) -> dict | None:
        """Tenta Reddit primeiro, depois fallback para meme-api."""
        meme = await self.fetch_meme_reddit(subreddit, seen)
        if not meme:
            meme = await self.fetch_meme_api(subreddit, seen)
        return meme

    # ── Painel ────────────────────────────────────────────────────────────────

    async def get_or_create_panel(self, guild: discord.Guild) -> discord.Message:
        channel = guild.get_channel(MEME_CHANNEL_ID)
        if not channel:
            raise ValueError(f'Canal de memes {MEME_CHANNEL_ID} não encontrado.')

        state = self.get_state(guild.id)
        view = MemeView(self)

        if guild.id in self._panel_messages:
            try:
                msg = self._panel_messages[guild.id]
                await msg.edit(embed=build_embed(state), view=view)
                return msg
            except discord.NotFound:
                pass

        async for old_msg in channel.history(limit=20):
            if old_msg.author == self.bot.user:
                try:
                    await old_msg.delete()
                except Exception:
                    pass

        msg = await channel.send(embed=build_embed(state), view=view)
        self._panel_messages[guild.id] = msg
        return msg

    async def update_panel(self, guild: discord.Guild):
        state = self.get_state(guild.id)
        view = MemeView(self)
        try:
            msg = self._panel_messages.get(guild.id)
            if msg:
                await msg.edit(embed=build_embed(state), view=view)
            else:
                await self.get_or_create_panel(guild)
        except discord.NotFound:
            await self.get_or_create_panel(guild)
        except Exception as e:
            logging.error(f'Erro ao atualizar painel de memes: {e}')

    async def post_meme(self, guild: discord.Guild):
        state = self.get_state(guild.id)
        subreddit = state.get('subreddit', 'brasil')
        seen: deque = state['seen_urls']

        meme = await self.fetch_meme(subreddit, seen)

        # Se não achou nada no subreddit atual, tenta outro PT-BR
        if not meme:
            alt = random.choice([s for s in SUBREDDITS_PTBR if s != subreddit])
            logging.info(f'Sem meme em r/{subreddit}, tentando r/{alt}')
            meme = await self.fetch_meme(alt, seen)

        # Último recurso: tenta qualquer subreddit da lista total
        if not meme:
            alt2 = random.choice(ALL_SUBREDDITS)
            meme = await self.fetch_meme(alt2, seen)

        if not meme:
            channel = guild.get_channel(MEME_CHANNEL_ID)
            if channel:
                await channel.send('❌ Não consegui buscar um meme agora. Tente novamente!', delete_after=5)
            return

        # Registra no histórico de vistos
        if meme.get('url'):
            seen.append(meme['url'])

        state['current_meme'] = meme
        await self.update_panel(guild)

    # ── Eventos ───────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_ready(self):
        await self.bot.wait_until_ready()
        for guild in self.bot.guilds:
            try:
                await self.get_or_create_panel(guild)
            except Exception as e:
                logging.warning(f'Painel de memes não iniciado em {guild.name}: {e}')

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return
        if message.channel.id == MEME_CHANNEL_ID:
            try:
                await message.delete()
            except Exception:
                pass

    async def cog_unload(self):
        if self._session and not self._session.closed:
            await self._session.close()


async def setup(bot: commands.Bot):
    await bot.add_cog(Memes(bot))
