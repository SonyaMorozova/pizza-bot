import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from bot import telegram_bot_api


class TestTelegramBotAPI(unittest.IsolatedAsyncioTestCase):
    @patch("bot.telegram_bot_api.api_request")
    async def test_get_updates(self, request):
        request.return_value = {"ok": True, "result": [{"update_id": 10}]}
        self.assertEqual(
            await telegram_bot_api.get_updates(offset=0), [{"update_id": 10}]
        )
        request.assert_awaited_once_with("getUpdates", offset=0)

    @patch("bot.telegram_bot_api.api_request")
    async def test_three_requests_overlap(self, request):
        started = asyncio.Queue()
        release = asyncio.Event()

        async def hold(method, **params):
            await started.put((method, params))
            await release.wait()
            return {"ok": True, "result": True}

        request.side_effect = hold
        task = asyncio.create_task(
            telegram_bot_api.respond_to_callback(
                callback_query_id="c1", chat_id=123, message_id=10, text="Next"
            )
        )
        try:
            calls = dict([await asyncio.wait_for(started.get(), 1) for _ in range(3)])
            self.assertEqual(
                calls,
                {
                    "deleteMessage": {"chat_id": 123, "message_id": 10},
                    "sendMessage": {"chat_id": 123, "text": "Next"},
                    "answerCallbackQuery": {"callback_query_id": "c1"},
                },
            )
            self.assertFalse(task.done())
        finally:
            release.set()
            await task

    @patch("bot.telegram_bot_api.api_request", new_callable=AsyncMock)
    async def test_stale_callback(self, request):
        request.side_effect = RuntimeError("rejected")
        self.assertIsNone(
            await telegram_bot_api.answer_callback_query(callback_query_id="c")
        )
        self.assertIsNone(
            await telegram_bot_api.delete_message(chat_id=1, message_id=2)
        )
