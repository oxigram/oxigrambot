"""Entries as Telegram rich messages (articles), plus a plain HTML fallback."""

from __future__ import annotations

import html
import re
from typing import Any

from oxigram.types import (
    InputRichBlock,
    InputRichBlockDetails,
    InputRichBlockFooter,
    InputRichBlockList,
    InputRichBlockListItem,
    InputRichBlockParagraph,
    InputRichBlockPreformatted,
    InputRichBlockSectionHeading,
    InputRichBlockTable,
    InputRichMessage,
    RichBlockTableCell,
    RichTextBold,
    RichTextCode,
    RichTextItalic,
    RichTextUrl,
)

from .docstring import Field
from .index import Entry, Index, Kind
from .text import truncate

# A rich message holds up to 32768 characters and 500 blocks; stay well under
MAX_CHARS = 30000
MAX_SIGNATURE = 3000
# Tables longer than this start collapsed
OPEN_ROWS = 12

_CODE = re.compile(r"`([^`]+)`")


def rich_inline(text: str) -> list[Any]:
    """Text with `backticks` as rich text: plain strings and code spans."""
    parts: list[Any] = []
    for i, piece in enumerate(_CODE.split(text)):
        if not piece:
            continue
        parts.append(RichTextCode(piece) if i % 2 else piece)
    return parts or [""]


def _table(fields: tuple[Field, ...], kind: Kind, budget: int) -> InputRichBlockTable:
    headers = {
        Kind.ENUM: ("Member", "Value", "Description"),
        Kind.ERROR: ("", "Value", ""),
    }.get(kind, ("Name", "Type", "Description"))
    show_type = any(f.type for f in fields)
    show_desc = any(f.description for f in fields)
    per_row = max(60, budget // max(1, len(fields)))

    def row(field: Field) -> list[RichBlockTableCell]:
        cells = [RichBlockTableCell([RichTextCode(field.name)])]
        if show_type:
            cells.append(RichBlockTableCell([RichTextCode(field.type)] if field.type else ""))
        if show_desc:
            cells.append(RichBlockTableCell(rich_inline(truncate(field.description, per_row))))
        return cells

    header = [RichBlockTableCell(headers[0], is_header=True)]
    if show_type:
        header.append(RichBlockTableCell(headers[1], is_header=True))
    if show_desc:
        header.append(RichBlockTableCell(headers[2], is_header=True))
    rows = [row(f) for f in fields]
    return InputRichBlockTable(
        [header, *rows] if kind is not Kind.ERROR else rows,
        is_bordered=True,
        is_striped=True,
        is_compact=len(fields) > OPEN_ROWS,
    )


def article(entry: Entry, others: list[Entry] | None = None, version: str | None = None) -> InputRichMessage:
    """The full rich message for one entry."""
    doc = entry.doc
    blocks: list[InputRichBlock] = [
        InputRichBlockSectionHeading([RichTextCode(entry.name)], size=2),
        InputRichBlockParagraph([RichTextItalic(entry.kind.label)]),
    ]
    budget = MAX_CHARS - len(entry.signature) - len(doc.example) - 1000

    description = doc.description or entry.summary
    for paragraph in description.split("\n\n")[:6]:
        blocks.append(InputRichBlockParagraph(rich_inline(truncate(paragraph, 1500))))
        budget -= min(len(paragraph), 1500)

    # an error's code and ID are in its table already
    if entry.signature and entry.kind is not Kind.ERROR:
        language = None if entry.kind.is_raw else "python"
        blocks.append(InputRichBlockPreformatted(truncate(entry.signature, MAX_SIGNATURE), language))

    if entry.fields:
        table = _table(entry.fields, entry.kind, max(4000, budget))
        title = f"{entry.fields_title} ({len(entry.fields)})"
        if len(entry.fields) > OPEN_ROWS:
            blocks.append(InputRichBlockDetails([RichTextBold(title)], [table]))
        else:
            blocks.append(InputRichBlockSectionHeading(entry.fields_title, size=3))
            blocks.append(table)

    if doc.returns:
        blocks.append(InputRichBlockSectionHeading("Returns", size=3))
        blocks.append(InputRichBlockParagraph(rich_inline(truncate(doc.returns, 1500))))

    if doc.raises:
        blocks.append(InputRichBlockSectionHeading("Raises", size=3))
        blocks.append(
            InputRichBlockList(
                [
                    InputRichBlockListItem(
                        [InputRichBlockParagraph([RichTextCode(r.name), " · ", *rich_inline(r.description)])]
                    )
                    for r in doc.raises
                ]
            )
        )

    if doc.example:
        blocks.append(InputRichBlockSectionHeading("Example", size=3))
        blocks.append(InputRichBlockPreformatted(truncate(doc.example, 4000), "python"))
    elif entry.usage:
        blocks.append(InputRichBlockSectionHeading("Usage", size=3))
        blocks.append(InputRichBlockPreformatted(entry.usage, "python"))

    if others:
        links: list[Any] = [RichTextBold("See also: ")]
        for i, other in enumerate(others):
            if i:
                links.append(", ")
            links.append(RichTextUrl([RichTextCode(other.name)], other.url))
        blocks.append(InputRichBlockParagraph(links))

    source = "Telegram API" if entry.kind.is_raw else "oxigram.dev"
    footer: list[Any] = [RichTextUrl(f"Read it on {source}", entry.url)]
    if version:
        footer.append(f" · oxigram {version}")
    blocks.append(InputRichBlockFooter(footer))
    return InputRichMessage(blocks=blocks, skip_entity_detection=True)


def description(entry: Entry) -> str:
    """The grey line under an inline result's title."""
    summary = entry.summary.replace("`", "")
    return truncate(f"{entry.kind.label} · {summary}" if summary else entry.kind.label, 200)


# ---------------------------------------------------------------- HTML


def inline_code(text: str) -> str:
    """Escape for HTML, turning `backticks` into <code>."""
    return _CODE.sub(r"<code>\1</code>", html.escape(text, quote=False))


def entry_html(entry: Entry, others: list[Entry] | None = None) -> str:
    """A short plain-HTML version, for where rich messages can't go."""
    lines = [f"<b>{html.escape(entry.name)}</b> · <i>{entry.kind.label}</i>"]
    if entry.signature:
        language = "" if entry.kind.is_raw or entry.kind is Kind.ERROR else ' class="language-python"'
        signature = html.escape(truncate(entry.signature, 2500), quote=False)
        lines.append(f"<pre><code{language}>{signature}</code></pre>")
    if entry.summary:
        lines.append(inline_code(truncate(entry.summary, 900)))
    if others:
        links = ", ".join(f'<a href="{html.escape(o.url)}">{html.escape(o.name)}</a>' for o in others)
        lines.append(f"<b>See also:</b> {links}")
    return "\n\n".join(lines)


def about(index: Index) -> InputRichMessage:
    counts = index.counts()
    rows = [
        [
            RichBlockTableCell("What", is_header=True),
            RichBlockTableCell("Count", is_header=True, align="right"),
        ]
    ] + [
        [RichBlockTableCell(kind.plural), RichBlockTableCell(str(counts[kind]), align="right")]
        for kind in Kind
        if counts.get(kind)
    ]
    layer = f", layer {index.layer}" if index.layer else ""
    return InputRichMessage(
        blocks=[
            InputRichBlockSectionHeading("What's indexed", size=2),
            InputRichBlockParagraph(["oxigram ", RichTextCode(index.version), layer]),
            InputRichBlockTable(rows, is_bordered=True, is_striped=True),
        ]
    )


def help_message(username: str) -> InputRichMessage:
    at = f"@{username}"

    def item(*parts: Any) -> InputRichBlockListItem:
        return InputRichBlockListItem([InputRichBlockParagraph(list(parts))])

    def cmd(text: str) -> RichTextCode:
        return RichTextCode(text)

    return InputRichMessage(
        blocks=[
            InputRichBlockSectionHeading("oxigrambot", size=1),
            InputRichBlockParagraph(
                [
                    "Search ",
                    RichTextUrl("oxigram's documentation", "https://oxigram.dev/docs/"),
                    ": client methods, types, bound methods, enums, filters, update decorators, "
                    "errors and the raw API.",
                ]
            ),
            InputRichBlockSectionHeading("Inline", size=3),
            InputRichBlockParagraph(["In any chat, type ", cmd(f"{at} send_message"), " and pick a result."]),
            InputRichBlockSectionHeading("Commands", size=3),
            InputRichBlockParagraph(
                ["With ", cmd("/"), " or ", cmd("!"), ", here or in groups. Reply to a message to answer it."]
            ),
            InputRichBlockList(
                [
                    item(cmd("/docs query"), " best match for anything"),
                    item(cmd("/m"), " methods · ", cmd("/t"), " types · ", cmd("/bm"), " bound methods"),
                    item(cmd("/e"), " enums · ", cmd("/f"), " filters · ", cmd("/u"), " update decorators"),
                    item(cmd("/err"), " errors, by name or ID like ", cmd("FLOOD_WAIT_X")),
                    item(cmd("/r"), " raw API · ", cmd("/rf"), " raw functions · ", cmd("/rt"), " raw types"),
                    item(cmd("/about"), " what's indexed"),
                ]
            ),
            InputRichBlockSectionHeading("Tips", size=3),
            InputRichBlockList(
                [
                    item(
                        "Scopes work inline too: ",
                        cmd(f"{at} !t message"),
                        " or ",
                        cmd(f"{at} r: getHistory"),
                        ".",
                    ),
                    item("Raw results only show up with a scope, or when nothing else matches."),
                    item(
                        "Names match loosely: ",
                        cmd("sendmessage"),
                        ", ",
                        cmd("send message"),
                        " and ",
                        cmd("sendMessage"),
                        " all find ",
                        cmd("send_message"),
                        ".",
                    ),
                ]
            ),
        ]
    )
