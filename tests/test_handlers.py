import unittest
from unittest.mock import AsyncMock, Mock, patch

from bot.handlers.start_command import StartCommand
from bot.handlers.waiting_for_drink import WaitingForDrink
from bot.handlers.waiting_for_pizza_size import WaitingForPizzaSize
from bot.handlers.waiting_for_recipe import WaitingForRecipe
from bot.storage import Storage, default_state


class TestHandlers(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.storage = Mock(spec=Storage)
        self.state = default_state()

    def make_callback(self, data):
        return {
            "callback_query": {
                "id": "callback-1",
                "from": {"id": 123},
                "data": data,
                "message": {
                    "message_id": 10,
                    "chat": {"id": 456},
                },
            }
        }

    @patch(
        "bot.handlers.start_command.telegram_bot_api.send_message",
        new_callable=AsyncMock,
    )
    async def test_start_command(self, api):
        handler = StartCommand(self.storage)

        update = {
            "message": {
                "text": "/start",
                "from": {"id": 123},
                "chat": {"id": 456},
            }
        }

        self.assertTrue(handler.can_handle(update, self.state))

        await handler.handle(update, self.state)

        self.storage.save_user_state.assert_called_once_with(123, default_state())

        api.assert_awaited_once()
        self.assertEqual(len(api.mock_calls), 1)

    @patch(
        "bot.handlers.start_command.telegram_bot_api.send_message",
        new_callable=AsyncMock,
    )
    async def test_restart_order(self, api):
        handler = StartCommand(self.storage)

        self.state["current_state"] = "waiting_for_drink"
        self.state["order_content"]["recipe"] = "pepperoni"
        self.state["order_content"]["size"] = "large"

        update = {
            "message": {
                "text": "/start",
                "from": {"id": 123},
                "chat": {"id": 456},
            }
        }

        await handler.handle(update, self.state)

        self.storage.save_user_state.assert_called_once_with(123, default_state())

    @patch(
        "bot.handlers.waiting_for_recipe.telegram_bot_api.respond_to_callback",
        new_callable=AsyncMock,
    )
    async def test_choose_recipe(self, api):
        handler = WaitingForRecipe(self.storage)
        update = self.make_callback("pepperoni")

        self.assertTrue(handler.can_handle(update, self.state))

        await handler.handle(update, self.state)

        self.assertEqual(
            self.state["order_content"]["recipe"],
            "pepperoni",
        )

        self.assertEqual(
            self.state["current_state"],
            "waiting_for_pizza_size",
        )

        self.storage.save_user_state.assert_called_once_with(123, self.state)

        self.assert_callback_calls(api)

    @patch(
        "bot.handlers.waiting_for_pizza_size.telegram_bot_api.respond_to_callback",
        new_callable=AsyncMock,
    )
    async def test_choose_size(self, api):
        handler = WaitingForPizzaSize(self.storage)

        self.state["current_state"] = "waiting_for_pizza_size"
        self.state["order_content"]["recipe"] = "pepperoni"

        update = self.make_callback("large")

        self.assertTrue(handler.can_handle(update, self.state))

        await handler.handle(update, self.state)

        self.assertEqual(
            self.state["order_content"]["size"],
            "large",
        )

        self.assertEqual(
            self.state["current_state"],
            "waiting_for_drink",
        )

        self.storage.save_user_state.assert_called_once_with(123, self.state)

        self.assert_callback_calls(api)

    @patch(
        "bot.handlers.waiting_for_drink.telegram_bot_api.respond_to_callback",
        new_callable=AsyncMock,
    )
    async def test_choose_drink(self, api):
        handler = WaitingForDrink(self.storage)

        self.state["current_state"] = "waiting_for_drink"
        self.state["order_content"]["recipe"] = "pepperoni"
        self.state["order_content"]["size"] = "large"

        update = self.make_callback("none")

        self.assertTrue(handler.can_handle(update, self.state))

        await handler.handle(update, self.state)

        self.assertEqual(
            self.state["order_content"]["drink"],
            "none",
        )

        self.assertEqual(
            self.state["current_state"],
            "order_finished",
        )

        self.storage.save_user_state.assert_called_once_with(123, self.state)

        self.assert_callback_calls(api)

        text = api.call_args.kwargs["text"]

        self.assertIn("Пепперони", text)
        self.assertIn("Большая", text)
        self.assertIn("Без напитка", text)

    async def test_unknown_callback(self):
        handler = WaitingForRecipe(self.storage)
        update = self.make_callback("unknown")

        self.assertFalse(handler.can_handle(update, self.state))

    async def test_unknown_message(self):
        handler = StartCommand(self.storage)

        update = {
            "message": {
                "text": "Привет",
                "from": {"id": 123},
                "chat": {"id": 456},
            }
        }

        self.assertFalse(handler.can_handle(update, self.state))

    def assert_callback_calls(self, api):
        api.assert_awaited_once()
        params = api.call_args.kwargs
        self.assertEqual(params["chat_id"], 456)
        self.assertEqual(params["message_id"], 10)
        self.assertEqual(params["callback_query_id"], "callback-1")


if __name__ == "__main__":
    unittest.main()
