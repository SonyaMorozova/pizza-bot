import json
import os
import urllib.parse
import urllib.request

TOKEN = os.environ["TELEGRAM_TOKEN"]
BASE_URL = os.environ.get("TELEGRAM_BASE_URL", "https://api.telegram.org")


def api_request(method, **params):
    url = f"{BASE_URL}/bot{TOKEN}/{method}"
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(url, data=data) as r:
        payload = json.loads(r.read())
    assert payload["ok"]
    return payload


def get_updates(**params):
    return api_request("getUpdates", **params)["result"]


def send_message(**params):
    return api_request("sendMessage", **params)


def send_sticker(**params):
    return api_request("sendSticker", **params)


def send_video_note(**params):
    return api_request("sendVideoNote", **params)


def answer_callback_query(**params):
    try:
        return api_request("answerCallbackQuery", **params)
    except Exception:
        pass


def edit_message_reply_markup(**params):
    return api_request("editMessageReplyMarkup", **params)


def delete_message(**params):
    try:
        return api_request("deleteMessage", **params)
    except Exception:
        pass
