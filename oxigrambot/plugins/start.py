"""/start and /help."""

from __future__ import annotations

from oxigram import Client, filters
from oxigram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from .. import render
from ..replies import send_rich

HELP_HTML = (
    "<b>oxigrambot</b> searches oxigram's documentation. Type <code>@{username} query</code> "
    "in any chat, or use <code>/docs query</code>. See /about for what's indexed."
)


@Client.on_message(filters.command(["start", "help"]))
async def help_command(client: Client, message: Message) -> None:
    username = client.me.username if client.me and client.me.username else "oxigrambot"
    await send_rich(
        client,
        message,
        render.help_message(username),
        HELP_HTML.format(username=username),
        reply_markup=InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("🔎 Search inline", switch_inline_query_current_chat="")],
                [InlineKeyboardButton("📖 oxigram.dev", url="https://oxigram.dev/docs/")],
            ]
        ),
    )
