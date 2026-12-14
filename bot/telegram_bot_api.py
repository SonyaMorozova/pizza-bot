import asyncio
import json
import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import aiohttp

TOKEN = os.environ.get("TELEGRAM_TOKEN")
BASE_URL = os.environ.get(
    "TELEGRAM_BASE_URL", "https://api.telegram.org"
).rstrip("/")

_session: aiohttp.ClientSession | None = None
logger = logging.getLogger(__name__)


@asynccontextmanager
async def session() -> AsyncGenerator[None, None]:
    global _session

    if not TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN is required")

    connector = aiohttp.TCPConnector(limit=0)
    timeout = aiohttp.ClientTimeout(total=70)

    async with aiohttp.ClientSession(
        connector=connector, timeout=timeout
    ) as client:
        _session = client
        try:
            yield
        finally:
            _session = None


async def api_request(method, **params):
    if _session is None:
        raise RuntimeError("Telegram HTTP session is not running")

    url = f"{BASE_URL}/bot{TOKEN}/{method}"

    def encode(value):
        if isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    data = {key: encode(value) for key, value in params.items()}

    async with _session.post(url, data=data) as response:
        response.raise_for_status()
        payload = await response.json(content_type=None)

    if not payload.get("ok"):
        raise RuntimeError(f"Telegram rejected {method}")

    return payload


async def get_updates(**params):
    return (await api_request("getUpdates", **params))["result"]


async def send_message(**params):
    return await api_request("sendMessage", **params)


async def answer_callback_query(**params):
    try:
        return await api_request("answerCallbackQuery", **params)
    except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError):
        logger.warning("answerCallbackQuery failed")
        return None


async def delete_message(**params):
    try:
        return await api_request("deleteMessage", **params)
    except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError):
        logger.warning("deleteMessage failed")
        return None


async def respond_to_callback(
    *, callback_query_id, message_id, chat_id, **params
):
    results = await asyncio.gather(
        delete_message(chat_id=chat_id, message_id=message_id),
        send_message(chat_id=chat_id, **params),
        answer_callback_query(callback_query_id=callback_query_id),
        return_exceptions=True,
    )

    for result in results:
        if isinstance(result, BaseException):
            raise result
