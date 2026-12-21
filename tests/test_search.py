from __future__ import annotations

import pytest

from oxigrambot.index import Index, Kind
from oxigrambot.search import parse_query, search
from oxigrambot.text import clean_rst, normalize, summary_of


@pytest.fixture(scope="module")
def index() -> Index:
    return Index.build()


def first(index: Index, query: str):
    results = search(index, query, limit=1)
    assert results, f"no results for {query!r}"
    return results[0]


def test_every_kind_is_indexed(index: Index) -> None:
    counts = index.counts()
    for kind in Kind:
        assert counts.get(kind, 0) > 0, kind


@pytest.mark.parametrize(
    ("query", "kind", "name"),
    [
        ("send_message", Kind.METHOD, "send_message"),
        ("sendMessage", Kind.METHOD, "send_message"),
        ("send message", Kind.METHOD, "send_message"),
        ("Message", Kind.TYPE, "Message"),
        ("reply_text", Kind.BOUND_METHOD, "Message.reply_text"),
        ("ChatType", Kind.ENUM, "ChatType"),
        ("ParseMode.HTML", Kind.ENUM_MEMBER, "ParseMode.HTML"),
        ("on_message", Kind.DECORATOR, "Client.on_message"),
        ("MessageHandler", Kind.DECORATOR, "Client.on_message"),
        ("!f text", Kind.FILTER, "filters.text"),
        ("FLOOD_WAIT_X", Kind.ERROR, "FloodWait"),
        ("!rf messages.sendMessage", Kind.RAW_FUNCTION, "raw.functions.messages.SendMessage"),
        ("rt: inputPeerUser", Kind.RAW_TYPE, "raw.types.InputPeerUser"),
    ],
)
def test_best_match(index: Index, query: str, kind: Kind, name: str) -> None:
    entry = first(index, query)
    assert (entry.kind, entry.name) == (kind, name)


def test_raw_is_hidden_unless_needed(index: Index) -> None:
    assert all(e.kind not in (Kind.RAW_FUNCTION, Kind.RAW_TYPE) for e in search(index, "message"))
    # nothing else is close: raw results fill in
    assert first(index, "getFullChannel").kind is Kind.RAW_FUNCTION


def test_scopes() -> None:
    assert parse_query("!t message").kinds == (Kind.TYPE,)
    assert parse_query("t: message").text == "message"
    assert parse_query("!t").text == "" and parse_query("!t").kinds == (Kind.TYPE,)
    # a plain word is never a scope
    assert parse_query("t message").kinds is None
    assert parse_query("!nope message").kinds is None


def test_urls(index: Index) -> None:
    by_name = {e.name: e for e in index.entries}
    assert by_name["send_message"].url == "https://oxigram.dev/docs/client/send_message/"
    assert by_name["Message"].url == "https://oxigram.dev/docs/types/Message/"
    assert by_name["Message.reply_text"].url == "https://oxigram.dev/docs/bound-methods/Message.reply_text/"
    assert by_name["ChatType"].url == "https://oxigram.dev/docs/enums/ChatType/"
    assert by_name["Client.on_message"].url == "https://oxigram.dev/docs/updates/#on_message"
    assert by_name["FloodWait"].url == "https://oxigram.dev/docs/errors/#oxigram.errors.FloodWait"
    assert (
        by_name["raw.functions.messages.SendMessage"].url
        == "https://corefork.telegram.org/method/messages.sendMessage"
    )


def test_text_helpers() -> None:
    assert normalize("Send_Message") == normalize("send message") == "sendmessage"
    assert clean_rst(":meth:`Client.send_photo` and :class:`~oxigram.types.Message`") == (
        "`Client.send_photo` and `Message`"
    )
    assert summary_of("First line\ncontinues.\n\nSecond paragraph.") == "First line continues."
