"""/about: the indexed oxigram version and what the index holds."""

from __future__ import annotations

from oxigram import Client, filters
from oxigram.types import Message

from .. import render
from ..index import get_index
from ..replies import send_rich


@Client.on_message(filters.command("about", prefixes=["/", "!"]))
async def about_command(client: Client, message: Message) -> None:
    index = get_index()
    counts = ", ".join(f"{n} {kind.plural.lower()}" for kind, n in index.counts().items())
    await send_rich(client, message, render.about(index), f"oxigram {index.version}: {counts}")
