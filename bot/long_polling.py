import asyncio
import logging

import aiohttp

from bot import telegram_bot_api
from bot.dispatcher import Dispatcher

logger = logging.getLogger(__name__)


async def start_long_polling(dispatcher: Dispatcher) -> None:
    next_update_offset = 0
    pending: set[asyncio.Task[None]] = set()

    def on_done(task: asyncio.Task[None]) -> None:
        pending.discard(task)

        if not task.cancelled() and task.exception() is not None:
            logger.error(
                "Update processing failed: %s",
                type(task.exception()).__name__,
            )

    try:
        while True:
            try:
                updates = await telegram_bot_api.get_updates(
                    offset=next_update_offset,
                    timeout=30,
                    limit=100,
                    allowed_updates=["message", "callback_query"],
                )
            except (
                aiohttp.ClientError,
                asyncio.TimeoutError,
                RuntimeError,
                ValueError,
            ):
                logger.warning("getUpdates failed; retrying")
                await asyncio.sleep(0.5)
                continue

            for update in updates:
                next_update_offset = max(
                    next_update_offset, update["update_id"] + 1
                )

                task = asyncio.create_task(
                    dispatcher.dispatch(update)
                )

                pending.add(task)
                task.add_done_callback(on_done)

    finally:
        for task in pending:
            task.cancel()

        await asyncio.gather(
            *pending, return_exceptions=True
        )