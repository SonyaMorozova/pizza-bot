import asyncio
import logging

from bot import long_polling, telegram_bot_api
from bot.dispatcher import Dispatcher
from bot.handlers import get_handlers
from bot.sqlite_storage import SQLiteStorage


async def main() -> None:
    async with telegram_bot_api.session():
        storage = SQLiteStorage()
        dispatcher = Dispatcher(storage)
        dispatcher.add_handlers(*get_handlers(storage))
        await long_polling.start_long_polling(dispatcher)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBye!")
