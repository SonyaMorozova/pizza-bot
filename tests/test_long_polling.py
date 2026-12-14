import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import web

from bot import pizza_menu, telegram_bot_api
from bot.dispatcher import Dispatcher
from bot.handlers import get_handlers
from bot.long_polling import start_long_polling
from bot.sqlite_storage import SQLiteStorage


def start(update_id, user, chat, text="/start"):
    return {
        "update_id": update_id,
        "message": {"from": {"id": user}, "chat": {"id": chat}, "text": text},
    }


def callback(update_id, user, chat, data):
    return {
        "update_id": update_id,
        "callback_query": {
            "id": str(update_id),
            "from": {"id": user},
            "data": data,
            "message": {"chat": {"id": chat}, "message_id": update_id + 100},
        },
    }


class TestLongPolling(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = asyncio.Queue()
        self.replies = []
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = SQLiteStorage(str(Path(self.tmp.name) / "users.db"))
        dispatcher = Dispatcher(self.storage)
        dispatcher.add_handlers(*get_handlers(self.storage))
        app = web.Application()
        app.router.add_post("/bottest-token/{method}", self.handle_request)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        port = self.runner.addresses[0][1]
        self.token_patch = patch.object(telegram_bot_api, "TOKEN", "test-token")
        self.url_patch = patch.object(
            telegram_bot_api, "BASE_URL", f"http://127.0.0.1:{port}"
        )
        self.token_patch.start()
        self.url_patch.start()
        self.addCleanup(self.token_patch.stop)
        self.addCleanup(self.url_patch.stop)
        self.session = telegram_bot_api.session()
        await self.session.__aenter__()
        self.bot = asyncio.create_task(start_long_polling(dispatcher))

    async def asyncTearDown(self):
        self.bot.cancel()
        await asyncio.gather(self.bot, return_exceptions=True)
        for reply in self.replies:
            if not reply.done():
                reply.set_result([])
        await self.session.__aexit__(None, None, None)
        await self.runner.cleanup()

    async def handle_request(self, request):
        params = dict(await request.post())
        reply = asyncio.get_running_loop().create_future()
        self.replies.append(reply)
        await self.calls.put((request.match_info["method"], params, reply))
        result = await reply
        return web.json_response({"ok": True, "result": result})

    async def take(self, count):
        return [await asyncio.wait_for(self.calls.get(), 1) for _ in range(count)]

    async def quiet(self):
        with self.assertRaises(asyncio.TimeoutError):
            await asyncio.wait_for(self.calls.get(), 0.05)

    def poll(self, calls, offset):
        polls = [call for call in calls if call[0] == "getUpdates"]
        self.assertEqual(len(polls), 1)
        _, params, reply = polls[0]
        self.assertEqual(int(params["offset"]), offset)
        self.assertTrue(5 <= int(params["timeout"]) <= 60)
        self.assertTrue(1 <= int(params["limit"]) <= 100)
        self.assertCountEqual(
            json.loads(params["allowed_updates"]), ["message", "callback_query"]
        )
        return reply

    def messages(self, calls):
        return [call for call in calls if call[0] == "sendMessage"]

    def verify_callback(self, calls, update_id, chat):
        outgoing = {
            method: (params, reply)
            for method, params, reply in calls
            if method != "getUpdates"
        }
        self.assertCountEqual(
            outgoing, ["deleteMessage", "sendMessage", "answerCallbackQuery"]
        )
        self.assertEqual(len([c for c in calls if c[0] != "getUpdates"]), 3)
        self.assertEqual(
            outgoing["deleteMessage"][0],
            {"chat_id": str(chat), "message_id": str(update_id + 100)},
        )
        self.assertEqual(
            outgoing["answerCallbackQuery"][0], {"callback_query_id": str(update_id)}
        )
        self.assertEqual(outgoing["sendMessage"][0]["chat_id"], str(chat))
        return outgoing

    async def test_empty_poll_and_two_users(self):
        first = self.poll(await self.take(1), 0)
        await self.quiet()
        first.set_result([])
        second = self.poll(await self.take(1), 0)
        await self.quiet()
        second.set_result([start(10, 1, 101), start(11, 2, 202)])
        calls = await self.take(3)
        self.poll(calls, 12)
        messages = self.messages(calls)
        self.assertCountEqual([c[1]["chat_id"] for c in messages], ["101", "202"])
        for _, params, reply in messages:
            self.assertEqual(
                json.loads(params["reply_markup"]),
                json.loads(pizza_menu.recipes_keyboard()),
            )
            self.assertFalse(reply.done())
        await self.quiet()

    async def test_callback_batch_and_order(self):
        first = self.poll(await self.take(1), 0)
        first.set_result([start(1, 7, 100)])
        calls = await self.take(2)
        poll = self.poll(calls, 2)
        self.messages(calls)[0][2].set_result({})
        poll.set_result(
            [callback(2, 7, 101, "pepperoni"), callback(3, 7, 102, "large")]
        )
        calls = await self.take(4)
        poll = self.poll(calls, 4)
        outgoing = self.verify_callback(calls, 2, 101)
        self.assertEqual(
            json.loads(outgoing["sendMessage"][0]["reply_markup"]),
            json.loads(pizza_menu.sizes_keyboard()),
        )
        await self.quiet()
        outgoing["sendMessage"][1].set_result({})
        outgoing["deleteMessage"][1].set_result(True)
        await self.quiet()
        outgoing["answerCallbackQuery"][1].set_result(True)
        outgoing = self.verify_callback(await self.take(3), 3, 102)
        self.assertEqual(
            json.loads(outgoing["sendMessage"][0]["reply_markup"]),
            json.loads(pizza_menu.drinks_keyboard()),
        )
        for _, reply in outgoing.values():
            reply.set_result(True)
        poll.set_result([callback(4, 7, 103, "none")])
        calls = await self.take(4)
        self.poll(calls, 5)
        outgoing = self.verify_callback(calls, 4, 103)
        text = outgoing["sendMessage"][0]["text"]
        for label in ("Пепперони", "Большая", "Без напитка"):
            self.assertIn(label, text)
        await self.quiet()
