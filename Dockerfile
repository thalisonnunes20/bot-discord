FROM denoland/deno:bin AS deno

FROM python:3.12-slim

LABEL org.opencontainers.image.source="https://github.com/thalisonnunes20/bot-discord"
LABEL org.opencontainers.image.description="Discord Bot (Music, Memes, Images, YouTube Notifications)"

COPY --from=deno /deno /usr/local/bin/deno

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libopus0 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/bash appuser

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY bot.py entrypoint.py ./
COPY cogs/ ./cogs/

RUN mkdir -p /app/data && chown -R appuser:appuser /app

CMD ["python", "entrypoint.py"]
