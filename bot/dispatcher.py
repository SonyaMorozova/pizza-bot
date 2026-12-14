import asyncio
from weakref import WeakValueDictionary

from bot import telegram_bot_api
from bot.handler import Handler, HandlerStatus
from bot.storage import Storage, user_id_from_update


class Dispatcher:
    def __init__(self, storage: Storage) -> None:
        self._storage = storage
        self._handlers: list[Handler] = []
        self._locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()

    def add_handlers(self, *handlers: Handler) -> None:
        self._handlers.extend(handlers)

    async def dispatch(self, update: dict) -> None:
        user_id = user_id_from_update(update)

        if user_id is None:
            return

        lock = self._locks.get(user_id)

        if lock is None:
            lock = asyncio.Lock()
            self._locks[user_id] = lock

        async with lock:
            state = self._storage.get_user_state(user_id)

            for handler in self._handlers:
                if handler.can_handle(update, state):
                    if await handler.handle(update, state) == HandlerStatus.STOP:
                        return

            if "callback_query" in update:
                await telegram_bot_api.answer_callback_query(
                    callback_query_id=update["callback_query"]["id"],
                )
