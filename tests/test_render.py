from __future__ import annotations

import pytest

from oxigrambot import render
from oxigrambot.docstring import parse
from oxigrambot.index import Index, Kind


@pytest.fixture(scope="module")
def index() -> Index:
    return Index.build()


_NOT_TEXT = {"type", "language", "align", "valign"}


def _text_length(value: object) -> int:
    if isinstance(value, str):
        return len(value)
    if isinstance(value, dict):
        return sum(_text_length(v) for k, v in value.items() if k not in _NOT_TEXT)
    if isinstance(value, list):
        return sum(_text_length(v) for v in value)
    return 0


def _native_size(rich) -> int:
    """The text a rich message carries. Converting it the way oxigram does
    before sending also checks every block and rich text."""
    native, media = rich._to_native()
    assert not media
    return _text_length(native)


def test_every_article_builds_and_fits(index: Index) -> None:
    for entry in index.entries:
        rich = render.article(entry, index.entries[:5], index.version)
        blocks = rich.blocks or []
        assert len(blocks) < 500, entry.name
        assert _native_size(rich) < 32768, entry.name
        assert len(render.entry_html(entry)) < 4096, entry.name


def test_method_article_has_the_docs(index: Index) -> None:
    entry = next(e for e in index.entries if e.name == "send_message")
    assert [f.name for f in entry.fields][:2] == ["chat_id", "text"]
    assert entry.fields[1].type == "str"
    assert entry.doc.returns
    assert "send_message" in entry.doc.example
    kinds = [type(b).__name__ for b in render.article(entry).blocks or []]
    assert "InputRichBlockPreformatted" in kinds
    assert "InputRichBlockDetails" in kinds  # many parameters: collapsed


def test_help_and_about_build(index: Index) -> None:
    _native_size(render.help_message("oxigrambot"))
    _native_size(render.about(index))


def test_raw_fields(index: Index) -> None:
    entry = next(e for e in index.entries if e.name == "raw.types.InputPeerUser")
    assert entry.kind is Kind.RAW_TYPE
    assert [(f.name, f.type) for f in entry.fields] == [("user_id", "long"), ("access_hash", "long")]


def test_docstring_parser() -> None:
    doc = parse(
        """Do a thing.

        More about it, with ``code``.

        Args:
            chat_id: The chat, by id or
                username.
            text (str): The text.

        Returns:
            The sent message.

        Raises:
            ValueError: When it's wrong.

        Example:
            ```python
            await app.thing(1, "hi")
            ```
        """
    )
    assert doc.description == "Do a thing.\n\nMore about it, with `code`."
    assert [(f.name, f.type, f.description) for f in doc.params] == [
        ("chat_id", "", "The chat, by id or username."),
        ("text", "str", "The text."),
    ]
    assert doc.returns == "The sent message."
    assert doc.raises[0].name == "ValueError"
    assert doc.example == 'await app.thing(1, "hi")'
