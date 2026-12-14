import tempfile
import unittest
from itertools import product
from pathlib import Path
from unittest.mock import patch

from bot import pizza_menu
from bot.dispatcher import Dispatcher
from bot.handlers import get_handlers
from bot.sqlite_storage import SQLiteStorage
from tests.test_long_polling import callback, start


class TestOrders(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.storage = SQLiteStorage(str(Path(tmp.name) / "users.db"))
        self.dispatcher = Dispatcher(self.storage)
        self.dispatcher.add_handlers(*get_handlers(self.storage))

    @patch("bot.telegram_bot_api.api_request")
    async def test_all_75_combinations(self, api):
        api.return_value = {"ok": True, "result": True}
        for recipe, size, drink in product(
            pizza_menu.RECIPES, pizza_menu.SIZES, pizza_menu.DRINKS
        ):
            with self.subTest(recipe=recipe[0], size=size[0], drink=drink[0]):
                api.reset_mock()
                await self.dispatcher.dispatch(start(1, 7, 100))
                await self.dispatcher.dispatch(callback(2, 7, 101, recipe[0]))
                await self.dispatcher.dispatch(callback(3, 7, 102, size[0]))
                await self.dispatcher.dispatch(callback(4, 7, 103, drink[0]))
                self.assertEqual(api.await_count, 10)
                messages = [
                    call.kwargs
                    for call in api.await_args_list
                    if call.args[0] == "sendMessage"
                ]
                self.assertEqual(len(messages), 4)
                self.assertEqual(messages[-1]["chat_id"], 103)
                for label in (recipe[1], size[1], drink[1]):
                    self.assertIn(label, messages[-1]["text"])
                self.assertEqual(
                    self.storage.get_user_state(7)["current_state"], "order_finished"
                )

    @patch("bot.telegram_bot_api.api_request")
    async def test_reset_and_unknown_input(self, api):
        api.return_value = {"ok": True, "result": True}
        await self.dispatcher.dispatch(start(1, 7, 100))
        await self.dispatcher.dispatch(callback(2, 7, 100, "pepperoni"))
        await self.dispatcher.dispatch(callback(3, 7, 100, "large"))
        api.reset_mock()
        await self.dispatcher.dispatch(start(4, 7, 200, "/start "))
        api.assert_not_awaited()
        await self.dispatcher.dispatch(callback(5, 7, 200, "unknown"))
        api.assert_awaited_once_with("answerCallbackQuery", callback_query_id="5")
        await self.dispatcher.dispatch(start(6, 7, 200))
        await self.dispatcher.dispatch(callback(7, 7, 200, "hawaiian"))
        await self.dispatcher.dispatch(callback(8, 7, 200, "medium"))
        await self.dispatcher.dispatch(callback(9, 7, 200, "juice"))
        messages = [
            call.kwargs["text"]
            for call in api.await_args_list
            if call.args[0] == "sendMessage"
        ]
        self.assertIn("Гавайская", messages[-1])
        self.assertIn("Средняя", messages[-1])
        self.assertIn("Сок", messages[-1])
        self.assertNotIn("Пепперони", messages[-1])
