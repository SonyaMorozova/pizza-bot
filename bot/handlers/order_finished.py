from bot import telegram_bot_api
from bot.handler import Handler, HandlerStatus


class OrderFinished(Handler):
    def can_handle(self, update: dict, state: dict) -> bool:
        return (
            state.get("current_state") == "order_finished"
            and "callback_query" in update
        )

    async def handle(self, update: dict, state: dict) -> HandlerStatus:
        cq = update["callback_query"]
        await telegram_bot_api.answer_callback_query(callback_query_id=cq["id"])
        return HandlerStatus.STOP
