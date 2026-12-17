import discord
from discord.ext import commands
import aiohttp
import logging
import os
import random
import json

IMAGE_CHANNEL_ID = int(os.getenv('IMAGE_CHANNEL_ID', 0))
RULE34_USER_ID = os.getenv('RULE34_USER_ID', '')
RULE34_API_KEY = os.getenv('RULE34_API_KEY', '')

# Quantidade mínima de posts que um resultado precisa ter para que o filtro
# de recência seja aplicado. Se a busca retornar menos que isso, nenhum post
# é descartado (evita listas vazias em tags pouco populares).
_RECENCY_MIN_POOL = 20

# Proporção de posts mais recentes a descartar (0.0 a 1.0).
# 0.3 = descarta os 30% com IDs mais altos (mais novos) da lista retornada.
_RECENCY_DISCARD_RATIO = 0.3

# Intervalo de páginas que serão sorteadas aleatoriamente a cada requisição.
# A API do Rule34 usa pid (page id) com incrementos de 'limit' (100 posts por página).
# Páginas 0–49 cobrem os primeiros 5 000 posts de qualquer busca.
_PAGE_MIN = 0
_PAGE_MAX = 49

# ─── Painel de botões ─────────────────────────────────────────────────────────

class ImageView(discord.ui.View):
    def __init__(self, cog: 'Images'):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label='🎲 Nova Imagem',
        style=discord.ButtonStyle.primary,
        custom_id='image:next'
    )
    async def btn_novo(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        await self.cog.post_image(interaction.guild)

    @discord.ui.button(
        label='🏷️ Mudar Tags',
        style=discord.ButtonStyle.secondary,
        custom_id='image:tags'
    )
    async def btn_tags(self, interaction: discord.Interaction, _):
        state = self.cog.get_state(interaction.guild.id)
        current_tags = state.get('tags', 'random')
        await interaction.response.send_modal(TagModal(self.cog, interaction.guild, current_tags))


class TagModal(discord.ui.Modal, title='Mudar Tags de Imagem'):
    def __init__(self, cog: 'Images', guild: discord.Guild, current_tags: str):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.tags_input = discord.ui.TextInput(
            label='Tags (separadas por espaço)',
            placeholder='Ex: furry, hentai, waifu, etc.',
            default=current_tags,
            required=False,
            style=discord.TextStyle.short
        )
        self.add_item(self.tags_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        new_tags = self.tags_input.value.strip()
        state = self.cog.get_state(self.guild.id)
        state['tags'] = new_tags if new_tags else 'random'
        await interaction.followup.send(f'✅ Tags alteradas para: **{state["tags"]}**! Clique em 🎲 Nova Imagem.', ephemeral=True)
        await self.cog.post_image(self.guild)


# ─── Embed do painel ──────────────────────────────────────────────────────────

def build_embed(state: dict) -> discord.Embed:
    image_data = state.get('current_image')
    tags = state.get('tags', 'random')

    if not image_data:
        embed = discord.Embed(
            title='🖼️ Image Player',
            description=f'Clique em **🎲 Nova Imagem** para começar!\nTags atuais: `{tags}`',
            color=discord.Color.blue()
        )
        embed.set_footer(text='Nenhuma imagem carregada no momento.')
        return embed

    embed = discord.Embed(
        title=f'Imagem com tags: {tags}',
        url=image_data.get('file_url', ''),
        color=discord.Color.purple()
    )
    
    # Prioriza sample_url para o embed (geralmente menor que file_url mas maior que preview)
    display_url = image_data.get('sample_url') or image_data.get('file_url', '')
    embed.set_image(url=display_url)
    
    embed.set_footer(text=f'ID: {image_data.get("id", "?")} | Score: {image_data.get("score", "?")} | Rating: {image_data.get("rating", "?")}')
    return embed


# ─── Cog principal ────────────────────────────────────────────────────────────

class Images(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._states: dict[int, dict] = {}
        self._panel_messages: dict[int, discord.Message] = {}
        self._session: aiohttp.ClientSession | None = None

    def get_state(self, guild_id: int) -> dict:
        if guild_id not in self._states:
            self._states[guild_id] = {
                'current_image': None,
                'tags': 'random',
            }
        return self._states[guild_id]

    async def get_session(self) -> aiohttp.ClientSession:
        if not self._session or self._session.closed:
            # User-Agent de navegador real é necessário para evitar bloqueios do Cloudflare
            self._session = aiohttp.ClientSession(headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            })
        return self._session

    async def fetch_rule34_image(self, tags: str) -> dict | None:
        session = await self.get_session()
        try:
            # Se a tag for 'random', buscamos sem tags específicas para pegar posts recentes aleatórios
            query_tags = "" if tags.lower() == 'random' else tags

            # ── Verificação de quantidade total ───────────────────────────
            # Para tags específicas, primeiro verificamos quantos posts existem
            # para não sortear uma página vazia (como aconteceu com 'ilulu').
            max_pid = 0
            if query_tags:
                count_url = f'https://api.rule34.xxx/index.php?page=dapi&s=post&q=index&tags={query_tags.replace(" ", "+")}&limit=1&json=1'
                if RULE34_USER_ID and RULE34_API_KEY:
                    count_url += f'&user_id={RULE34_USER_ID}&api_key={RULE34_API_KEY}'
                
                async with session.get(count_url) as count_resp:
                    if count_resp.status == 200:
                        count_content = await count_resp.text()
                        try:
                            count_data = json.loads(count_content)
                            if isinstance(count_data, list) and len(count_data) > 0:
                                # A API não retorna o total no JSON de posts, mas podemos 
                                # inferir ou usar um método mais simples: se a primeira 
                                # página já é pequena, não precisamos de paginação aleatória.
                                # Se houver muitos posts, permitimos a paginação.
                                pass 
                        except: pass

            # Sorteia uma página aleatória dentro do intervalo configurado.
            page = random.randint(_PAGE_MIN, _PAGE_MAX)
            pid = page * 100

            # Construção da URL com autenticação se disponível e formato JSON
            url = (
                f'https://api.rule34.xxx/index.php'
                f'?page=dapi&s=post&q=index'
                f'&tags={query_tags.replace(" ", "+")}'
                f'&limit=100'
                f'&pid={pid}'
                f'&json=1'
            )
            
            if RULE34_USER_ID and RULE34_API_KEY:
                url += f'&user_id={RULE34_USER_ID}&api_key={RULE34_API_KEY}'
            
            logging.info(f'Buscando imagens Rule34 (página {page}): {url.split("api_key=")[0]}')
            
            async with session.get(url) as resp:
                if resp.status != 200:
                    logging.error(f'Erro API Rule34: Status {resp.status}')
                    return None
                
                content = await resp.text()
                
                if "Missing authentication" in content:
                    logging.error("Erro: A API do Rule34 agora exige autenticação (User ID e API Key).")
                    return "AUTH_REQUIRED"

                try:
                    data = json.loads(content)
                except json.JSONDecodeError:
                    # Se falhar o JSON na página sorteada, tentamos a página 0 como fallback
                    if pid > 0:
                        logging.warning(f"Página {page} vazia ou inválida para '{tags}', tentando página 0...")
                        return await self._fetch_fallback(query_tags)
                    return None
                
                if not data or not isinstance(data, list):
                    # Se a página sorteada estiver vazia, tenta a página 0
                    if pid > 0:
                        return await self._fetch_fallback(query_tags)
                    return None

                # ── Filtro de recência ────────────────────────────────────────
                if len(data) >= _RECENCY_MIN_POOL:
                    data_sorted = sorted(data, key=lambda p: p.get('id', 0), reverse=True)
                    cutoff = int(len(data_sorted) * _RECENCY_DISCARD_RATIO)
                    data = data_sorted[cutoff:]

                return random.choice(data)
                
        except Exception as e:
            logging.error(f'Erro ao buscar imagem do Rule34: {e}', exc_info=True)
            return None

    async def _fetch_fallback(self, query_tags: str) -> dict | None:
        """Busca na página 0 caso a página sorteada falhe ou esteja vazia."""
        session = await self.get_session()
        url = f'https://api.rule34.xxx/index.php?page=dapi&s=post&q=index&tags={query_tags.replace(" ", "+")}&limit=100&pid=0&json=1'
        if RULE34_USER_ID and RULE34_API_KEY:
            url += f'&user_id={RULE34_USER_ID}&api_key={RULE34_API_KEY}'
        
        async with session.get(url) as resp:
            if resp.status == 200:
                try:
                    data = json.loads(await resp.text())
                    if data and isinstance(data, list):
                        # Aplica filtro de recência também no fallback se houver posts suficientes
                        if len(data) >= _RECENCY_MIN_POOL:
                            data_sorted = sorted(data, key=lambda p: p.get('id', 0), reverse=True)
                            cutoff = int(len(data_sorted) * _RECENCY_DISCARD_RATIO)
                            data = data_sorted[cutoff:]
                        return random.choice(data)
                except: pass
        return None

    async def get_or_create_panel(self, guild: discord.Guild) -> discord.Message:
        channel = guild.get_channel(IMAGE_CHANNEL_ID)
        if not channel:
            return None

        state = self.get_state(guild.id)
        view = ImageView(self)

        if guild.id in self._panel_messages:
            try:
                msg = self._panel_messages[guild.id]
                await msg.edit(embed=build_embed(state), view=view)
                return msg
            except discord.NotFound:
                pass

        # Limpa mensagens antigas do bot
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
        view = ImageView(self)
        try:
            msg = self._panel_messages.get(guild.id)
            if msg:
                await msg.edit(embed=build_embed(state), view=view)
            else:
                await self.get_or_create_panel(guild)
        except discord.NotFound:
            await self.get_or_create_panel(guild)
        except Exception as e:
            logging.error(f'Erro ao atualizar painel de imagens: {e}')

    async def post_image(self, guild: discord.Guild):
        state = self.get_state(guild.id)
        tags = state.get('tags', 'random')

        result = await self.fetch_rule34_image(tags)
        
        channel = guild.get_channel(IMAGE_CHANNEL_ID)
        
        if result == "AUTH_REQUIRED":
            if channel:
                embed = discord.Embed(
                    title="⚠️ Autenticação Necessária",
                    description="A API do Rule34 agora exige **User ID** e **API Key**.\n\n"
                                "1. Crie uma conta em `rule34.xxx`\n"
                                "2. Vá em `My Account` > `Options` para pegar seu ID e API Key.\n"
                                "3. Configure no seu arquivo `.env` como:\n"
                                "`RULE34_USER_ID=seu_id`\n"
                                "`RULE34_API_KEY=sua_chave`",
                    color=discord.Color.red()
                )
                await channel.send(embed=embed, delete_after=30)
            return

        if not result:
            if channel:
                await channel.send(f'❌ Nenhuma imagem encontrada para as tags `{tags}` ou erro na API.', delete_after=10)
            state['current_image'] = None
            await self.update_panel(guild)
            return

        state['current_image'] = result
        await self.update_panel(guild)

    @commands.Cog.listener()
    async def on_ready(self):
        await self.bot.wait_until_ready()
        for guild in self.bot.guilds:
            try:
                await self.get_or_create_panel(guild)
            except Exception as e:
                logging.warning(f'Painel de imagens não iniciado em {guild.name}: {e}')

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return
        if message.channel.id == IMAGE_CHANNEL_ID:
            if not message.content.startswith(self.bot.command_prefix):
                try:
                    await message.delete()
                except Exception:
                    pass
            else:
                await self.bot.process_commands(message)

    async def cog_unload(self):
        if self._session and not self._session.closed:
            await self._session.close()


async def setup(bot: commands.Bot):
    await bot.add_cog(Images(bot))
