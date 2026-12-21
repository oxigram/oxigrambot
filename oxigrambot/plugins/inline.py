"""Inline mode: ``@oxigrambot query`` lists matches as articles."""

from __future__ import annotations

import hashlib
import logging

from oxigram import Client
from oxigram.enums import ParseMode
from oxigram.types import (
    InlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultsButton,
    InputMessageContent,
    InputRichMessageContent,
    InputTextMessageContent,
)

from .. import render
from ..index import Entry, Kind, get_index
from ..replies import markup
from ..search import search

log = logging.getLogger(__name__)

# Telegram's limit on results per answer
PAGE = 50


def _result_id(entry: Entry) -> str:
    # at most 64 bytes, unique per entry
    return hashlib.blake2s(f"{entry.kind.name}:{entry.name}".encode(), digest_size=16).hexdigest()


def _results(entries: list[Entry], query: str, version: str, rich: bool) -> list[InlineQueryResultArticle]:
    results = []
    for entry in entries:
        content: InputMessageContent
        if rich:
            content = InputRichMessageContent(render.article(entry, version=version))
        else:
            content = InputTextMessageContent(
                render.entry_html(entry), parse_mode=ParseMode.HTML, disable_web_page_preview=True
            )
        results.append(
            InlineQueryResultArticle(
                id=_result_id(entry),
                title=entry.name,
                description=render.description(entry),
                input_message_content=content,
                reply_markup=markup(entry, query),
            )
        )
    return results


@Client.on_inline_query()
async def inline(_: Client, query: InlineQuery) -> None:
    index = get_index()
    offset = int(query.offset) if query.offset.isdigit() else 0
    text = query.query.strip()

    if text:
        matches = search(index, text, limit=offset + PAGE + 1)
    else:
        # nothing typed yet: the guides, as a starting point
        matches = [e for e in index.entries if e.kind is Kind.GUIDE]
    page = matches[offset : offset + PAGE]
    next_offset = str(offset + PAGE) if len(matches) > offset + PAGE else ""

    button = None
    if offset == 0:
        label = "How to search" if page else "Nothing found · how to search"
        button = InlineQueryResultsButton(label, start_parameter="help")

    try:
        await query.answer(
            _results(page, text, index.version, rich=True),
            cache_time=300,
            next_offset=next_offset,
            button=button,
        )
    except Exception:
        log.warning("rich inline results refused, answering with HTML", exc_info=True)
        await query.answer(
            _results(page, text, index.version, rich=False),
            cache_time=300,
            next_offset=next_offset,
            button=button,
        )
