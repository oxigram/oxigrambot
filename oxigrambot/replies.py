"""Sending results: rich messages, with a plain HTML fallback."""

from __future__ import annotations

import logging

from oxigram import Client
from oxigram.enums import ParseMode
from oxigram.types import InlineKeyboardButton, InlineKeyboardMarkup, InputRichMessage, Message

from .index import Entry

log = logging.getLogger(__name__)


def markup(entry: Entry, again: str) -> InlineKeyboardMarkup:
    """The buttons under a result: its docs page, and a new search."""
    docs = "📖 Telegram API" if entry.kind.is_raw else "📖 Documentation"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(docs, url=entry.url),
                InlineKeyboardButton("🔎 Search", switch_inline_query_current_chat=again),
            ]
        ]
    )


async def send_rich(
    client: Client,
    message: Message,
    rich: InputRichMessage,
    fallback_html: str,
    *,
    reply_to: int | None = None,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Answer `message` with a rich message; plain HTML if Telegram refuses it."""
    reply_to = reply_to or message.id
    try:
        await client.send_rich_message(
            message.chat.id,
            rich,
            reply_to_message_id=reply_to,
            reply_markup=reply_markup,
        )
    except Exception:
        log.warning("rich message refused, sending HTML instead", exc_info=True)
        await client.send_message(
            message.chat.id,
            fallback_html,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
            reply_to_message_id=reply_to,
            reply_markup=reply_markup,
        )
