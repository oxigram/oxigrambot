"""Search commands: /docs for everything, /m /t /e ... for one kind.

They answer with ``/`` or ``!`` (``!m send_message``, as in groups), and
used as a reply they answer the replied-to message.
"""

from __future__ import annotations

import html

from oxigram import Client, filters
from oxigram.enums import ParseMode
from oxigram.types import Message

from .. import render
from ..index import get_index
from ..replies import markup, send_rich
from ..search import SCOPES, search

SEE_ALSO = 5

# command -> scope prefix understood by `search` ("" for none)
COMMANDS: dict[str, str] = {"docs": "", "search": "", **{scope: scope for scope in SCOPES}}


@Client.on_message(filters.command(list(COMMANDS), prefixes=["/", "!"]))
async def search_command(client: Client, message: Message) -> None:
    command = (message.command or [""])[0].lower()
    parts = (message.text or message.caption or "").split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else ""

    if not query:
        await message.reply_text(
            f"Usage: <code>/{command} query</code>, or search inline. /help for more.",
            parse_mode=ParseMode.HTML,
        )
        return

    scope = COMMANDS.get(command, "")
    full_query = f"!{scope} {query}" if scope else query
    index = get_index()
    results = search(index, full_query, limit=1 + SEE_ALSO)
    if not results:
        await message.reply_text(
            f"Nothing found for <code>{html.escape(query)}</code>.", parse_mode=ParseMode.HTML
        )
        return

    best, others = results[0], results[1:]
    await send_rich(
        client,
        message,
        render.article(best, others, index.version),
        render.entry_html(best, others),
        reply_to=message.reply_to_message.id if message.reply_to_message else message.id,
        reply_markup=markup(best, full_query),
    )
