"""Publish one Telegram channel post using the installed skill's settings."""

import argparse
import base64
import binascii
import http.client
import json
import os
import re
import sys
from pathlib import Path


class PublishError(Exception):
    pass


def config_path():
    skill_dir = Path(__file__).resolve().parents[1]
    workspace = skill_dir.parent.parent
    if skill_dir.parent.name == "skills" and workspace.name == "workspace":
        portable = workspace / "config.json"
        standard = workspace.parent / "config.json"
        if portable.is_file() != standard.is_file():
            return portable if portable.is_file() else standard
    raise PublishError("Pass the active Veles configuration file with --config.")


def destination(config):
    try:
        entry = json.loads(config.read_text(encoding="utf-8-sig"))["skills"]["entries"]["telegram-publish"]
        settings = entry["config"]
        if entry.get("enabled") is False:
            raise PublishError("The Telegram publishing skill is disabled.")
        url = settings["channelUrl"].strip().rstrip("/")
        bot = settings.get("botUsername", "").strip().removeprefix("@")
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        raise PublishError("Set channelUrl in this skill's configuration.") from None
    private = re.fullmatch(r"https://t\.me/c/([1-9][0-9]{0,12})(?:/[1-9][0-9]*)?", url)
    if private:
        return -1_000_000_000_000 - int(private[1]), bot
    public = re.fullmatch(r"https://t\.me/([A-Za-z][A-Za-z0-9_]{2,31})(?:/[1-9][0-9]*)?", url)
    if public:
        return "@" + public[1], bot
    raise PublishError("Use a public channel URL, https://t.me/c/<channel-id>, or a copied channel post link.")


def api_call(token, method, payload):
    connection = http.client.HTTPSConnection("api.telegram.org", timeout=20)
    try:
        connection.request("POST", f"/bot{token}/{method}", json.dumps(payload).encode(),
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        body = json.loads(response.read(1_048_576))
        if 400 <= response.status < 500 and isinstance(body, dict) and body.get("ok") is False:
            reason = str(body.get("description", "request rejected")).replace(token, "[redacted]")
            raise PublishError(f"Telegram rejected {method} ({response.status}): {reason[:200]}")
        if response.status != 200 or body.get("ok") is not True or not isinstance(body.get("result"), dict):
            raise ValueError("Unexpected Telegram response")
        return body["result"]
    except (OSError, http.client.HTTPException, ValueError, AttributeError):
        if method == "sendMessage":
            raise PublishError("Delivery unknown. Check the channel before sending again.") from None
        raise PublishError("Could not verify the channel or bot. No post was submitted.") from None
    finally:
        connection.close()


def publish(text, config):
    if not text.strip() or len(text) > 4096:
        raise PublishError("Supply one nonempty post of at most 4096 characters.")
    target, expected_bot = destination(config)
    token = os.environ.get("TELEGRAM_PUBLISH_TOKEN", "")
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise PublishError("Bind the bot token to the skill secret TELEGRAM_PUBLISH_TOKEN.")
    if expected_bot:
        bot = api_call(token, "getMe", {})
        if expected_bot.casefold() != str(bot.get("username", "")).casefold():
            raise PublishError("The connected bot differs from botUsername. No post was submitted.")
    chat = api_call(token, "getChat", {"chat_id": target})
    chat_id = chat.get("id")
    if chat.get("type") != "channel" or type(chat_id) is not int:
        raise PublishError("The configured URL must identify a broadcast channel.")
    post = api_call(token, "sendMessage", {"chat_id": chat_id, "text": text})
    message_id = post.get("message_id")
    if type(message_id) is not int or message_id <= 0 or post.get("chat", {}).get("id") != chat_id:
        raise PublishError("Telegram accepted the request without a usable receipt. Check the channel before resending.")
    path = chat.get("username") or f"c/{-chat_id - 1_000_000_000_000}"
    return {"message_id": message_id, "url": f"https://t.me/{path}/{message_id}"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--text")
    inputs.add_argument("--text-base64")
    args = parser.parse_args()
    try:
        text = args.text
        if text is None:
            text = base64.b64decode(args.text_base64, validate=True).decode("utf-8")
        print(json.dumps(publish(text, args.config or config_path())))
    except (binascii.Error, UnicodeError):
        parser.exit(1, "Invalid UTF-8 base64 post.\n")
    except PublishError as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
