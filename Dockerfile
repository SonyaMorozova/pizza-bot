FROM python:3.13-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

RUN python -m pip install --no-cache-dir "aiohttp>=3.10,<4"

COPY bot/ ./bot/

CMD ["python", "-m", "bot"]