import asyncio
import logging
from logging.handlers import RotatingFileHandler
import os
import sys

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()


def _load_opus() -> None:
    """Carrega a libopus em sistemas POSIX quando ainda não foi carregada."""
    if sys.platform == 'win32' or discord.opus.is_loaded():
        return
    for lib in ('libopus.so.0', 'libopus.so', 'libopus.0.dylib'):
        try:
            discord.opus.load_opus(lib)
            return
        except OSError:
            continue


_load_opus()

TOKEN = os.getenv('DISCORD_TOKEN', '').strip()
MUSIC_CHANNEL_ID = int(os.getenv('MUSIC_CHANNEL_ID', 0))
MEME_CHANNEL_ID = int(os.getenv('MEME_CHANNEL_ID', 0))
IMAGE_CHANNEL_ID = int(os.getenv('IMAGE_CHANNEL_ID', 0))
YOUTUBE_NOTIFY_CHANNEL_ID = int(os.getenv('YOUTUBE_NOTIFY_CHANNEL_ID', 0))
BOT_ACTIVITY = os.getenv('BOT_ACTIVITY', 'Use o Chat 🔫∫comandos')

# --- LOGGING ---
LOG_LEVEL_NAME = os.getenv('LOG_LEVEL', 'INFO').upper()
LOG_LEVEL = getattr(logging, LOG_LEVEL_NAME, logging.INFO)
LOG_FILE = os.getenv('LOG_FILE', 'bot.log')

log_dir = os.path.dirname(LOG_FILE)
if log_dir:
    os.makedirs(log_dir, exist_ok=True)

logging.basicConfig(
    level=LOG_LEVEL,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        RotatingFileHandler(
            LOG_FILE,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding='utf-8',
        ),
        logging.StreamHandler(),
    ],
)

logging.getLogger('discord').setLevel(logging.WARNING)
logging.getLogger('discord.http').setLevel(logging.WARNING)

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

PANEL_CHANNEL_IDS = {
    cid for cid in (MUSIC_CHANNEL_ID, IMAGE_CHANNEL_ID, MEME_CHANNEL_ID) if cid
}


@bot.event
async def on_ready():
    logging.info(f'✅ Bot conectado como {bot.user}')

    activity = discord.Activity(
        type=discord.ActivityType.playing,
        name=BOT_ACTIVITY
    )
    await bot.change_presence(status=discord.Status.online, activity=activity)

    for name, cid in [
        ('Música', MUSIC_CHANNEL_ID),
        ('Memes', MEME_CHANNEL_ID),
        ('Imagens', IMAGE_CHANNEL_ID),
        ('YouTube', YOUTUBE_NOTIFY_CHANNEL_ID),
    ]:
        if not cid:
            continue
        channel = bot.get_channel(cid)
        if channel:
            logging.info(f'✅ Canal de {name}: #{channel.name} ({cid})')
        else:
            logging.warning(f'⚠️ Canal de {name} ({cid}) não encontrado! Verifique o .env')


@bot.event
async def on_message(message: discord.Message):
    """Delega canais de painel para seus respectivos cogs e processa comandos nos demais."""
    if message.author.bot:
        return

    if message.channel.id in PANEL_CHANNEL_IDS:
        return

    await bot.process_commands(message)


async def main():
    if not TOKEN:
        raise RuntimeError('DISCORD_TOKEN não configurado no .env ou variáveis de ambiente.')

    async with bot:
        await bot.load_extension('cogs.music')
        await bot.load_extension('cogs.memes')
        await bot.load_extension('cogs.images')
        await bot.load_extension('cogs.youtube')
        await bot.start(TOKEN)


if __name__ == '__main__':
    asyncio.run(main())
