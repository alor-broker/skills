---
name: telegram-publish
description: Publish a text post to the user's configured Telegram channel. Use for “publish to my Telegram channel”, «опубликуй в моём Telegram-канале» and test posts.
metadata: {"veles":{"always":true,"requires":{"env":["TELEGRAM_PUBLISH_TOKEN"]}}}
---

# Publish to Telegram

For an explicit request to publish, take the final post text and run the installed `scripts/publish.py` once with `exec`, setting `skill="telegram-publish"`. Use the absolute script path relative to this manifest. Quote the text as a literal for the active shell. For arbitrary multiline text, pass `--text-base64` with its UTF-8 base64 instead. Example for a plain test post:

```
python "<skill-directory>/scripts/publish.py" --text "Тестовая публикация."
```

The helper reads this skill’s saved destination and receives its declared credential from Veles. It verifies the channel, submits one message and prints a JSON receipt. Return the post link in the user's language. On failure report the helper's reason and stop. On uncertain delivery, check the channel before any new submission. Do not search for settings or credentials, call other publishing tools, or reuse the private invite as a Bot API address.

## One-time setup

Set **channelUrl** to a public channel URL or copy a post link inside a private channel (`https://t.me/c/…/…`). A channel creation or photo update service message with “Copy Post Link” works for an empty channel. **botUsername** is optional and verifies the identity of the bot. Bind **TELEGRAM_PUBLISH_TOKEN** through Veles skill secrets to a bot that can publish in this channel. Keep the token out of chat and shell commands.

The usual and portable workspace layouts resolve automatically from the installed skill directory. For a custom workspace/configuration pair, pass the known active configuration path with `--config`. Never search for a different configuration. When configured, Veles preloads this manifest and grants its credential for the scoped invocation.
