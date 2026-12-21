"""Small text helpers shared by the index and the docstring parser."""

from __future__ import annotations

import inspect
import re

_ROLE = re.compile(r":(?:py:)?\w+:`([^`]+)`")
_LITERAL = re.compile(r"``([^`]+)``")


def normalize(text: str) -> str:
    """Lowercase with separators removed: ``send_message``, ``sendMessage``
    and ``Send Message`` all become ``sendmessage``."""
    return re.sub(r"[\s_.\-#:/]+", "", text.lower())


def _role_target(match: re.Match[str]) -> str:
    # :class:`~oxigram.types.Message` -> `Message`; :meth:`Client.send_photo` stays
    target = match.group(1)
    if target.startswith("~"):
        target = target.rsplit(".", 1)[-1]
    return f"`{target.removeprefix('oxigram.')}`"


def clean_rst(text: str) -> str:
    """Sphinx roles and ``literals`` down to Markdown-style `code`."""
    return _LITERAL.sub(r"`\1`", _ROLE.sub(_role_target, text))


def summary_of(doc: str | None) -> str:
    """The first paragraph of a docstring, on one line."""
    if not doc:
        return ""
    paragraph = inspect.cleandoc(doc).split("\n\n", 1)[0]
    return clean_rst(" ".join(line.strip() for line in paragraph.splitlines()))


def truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
