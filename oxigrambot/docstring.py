"""Google-style docstrings (what oxigram writes) split into their sections."""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass

from .text import clean_rst

_SECTION = re.compile(r"^(Args|Arguments|Parameters|Attributes|Returns|Yields|Raises|Examples?):\s*$")
# "name (type): description", "name: description"
_ITEM = re.compile(r"^(?P<name>\*{0,2}[\w.]+)(?:\s*\((?P<type>[^)]*)\))?:\s*(?P<desc>.*)$")
_FENCE = re.compile(r"```[\w-]*\n(.*?)```", re.S)


@dataclass(frozen=True, slots=True)
class Field:
    name: str
    type: str
    description: str


@dataclass(frozen=True, slots=True)
class Docstring:
    description: str = ""
    """Everything before the first section, paragraphs separated by blank lines."""
    params: tuple[Field, ...] = ()
    attributes: tuple[Field, ...] = ()
    returns: str = ""
    raises: tuple[Field, ...] = ()
    example: str = ""


def _join(lines: list[str]) -> str:
    """Wrapped lines into paragraphs, each on one line."""
    paragraphs = "\n".join(lines).strip().split("\n\n")
    return "\n\n".join(clean_rst(" ".join(line.strip() for line in p.splitlines())) for p in paragraphs if p)


def _items(lines: list[str]) -> tuple[Field, ...]:
    """A section's ``name (type): description`` items; continuation lines
    are indented further than the item."""
    items: list[tuple[str, str, list[str]]] = []
    base: int | None = None
    for line in lines:
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if base is None:
            base = indent
        match = _ITEM.match(line.strip()) if indent <= base else None
        if match:
            items.append((match["name"], match["type"] or "", [match["desc"]]))
        elif items:
            items[-1][2].append(line.strip())
    return tuple(Field(name, clean_rst(type_), _join([" ".join(desc)])) for name, type_, desc in items)


def parse(doc: str | None) -> Docstring:
    if not doc:
        return Docstring()
    sections: dict[str, list[str]] = {"": []}
    current = ""
    for line in inspect.cleandoc(doc).splitlines():
        match = _SECTION.match(line)
        if match:
            name = match.group(1)
            current = "Example" if name.startswith("Example") else name
            sections.setdefault(current, [])
        else:
            sections[current].append(line)

    def body(name: str) -> list[str]:
        return [line.removeprefix("    ") for line in sections.get(name, [])]

    example_text = "\n".join(body("Example"))
    fences = _FENCE.findall(example_text)
    example = "\n\n".join(f.rstrip() for f in fences) if fences else inspect.cleandoc(example_text)
    params = sections.get("Args") or sections.get("Arguments") or sections.get("Parameters") or []

    return Docstring(
        description=_join(sections[""]),
        params=_items(params),
        attributes=_items(sections.get("Attributes", [])),
        returns=_join(body("Returns") or body("Yields")),
        raises=_items(sections.get("Raises", [])),
        example=example,
    )
