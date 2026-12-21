"""The searchable index: every documented object of the installed oxigram.

The index is built by introspecting oxigram itself, following the same rules
oxigram.dev uses to decide what gets a page, so every link points at a page
that exists for this version:

- Client methods: public functions of ``Client`` -> /docs/client/<name>/
- types: ``oxigram.types.__all__`` -> /docs/types/<Name>/
- bound methods: async methods of a type -> /docs/bound-methods/<Type.method>/
- enums (and their members) -> /docs/enums/<Name>/
- filters -> /docs/filters/, update decorators -> /docs/updates/#on_x
- errors -> /docs/errors/#oxigram.errors.<Name>
- the raw API (the bundled TL schema) -> Telegram's API docs
"""

from __future__ import annotations

import ast
import enum
import inspect
import logging
import textwrap
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from typing import Any

from . import docstring
from .docstring import Docstring, Field
from .text import clean_rst, normalize, summary_of

log = logging.getLogger(__name__)

DOCS = "https://oxigram.dev/docs"
TL_DOCS = "https://corefork.telegram.org"


class Kind(enum.Enum):
    # (label, plural label, search priority: lower ranks first on ties)
    METHOD = ("Method", "Methods", 0)
    TYPE = ("Type", "Types", 1)
    BOUND_METHOD = ("Bound method", "Bound methods", 2)
    DECORATOR = ("Decorator", "Decorators", 3)
    FILTER = ("Filter", "Filters", 4)
    ENUM = ("Enum", "Enums", 5)
    ENUM_MEMBER = ("Enum member", "Enum members", 6)
    ERROR = ("Error", "Errors", 7)
    GUIDE = ("Guide", "Guides", 8)
    RAW_FUNCTION = ("Raw function", "Raw functions", 9)
    RAW_TYPE = ("Raw type", "Raw types", 10)

    @property
    def label(self) -> str:
        return self.value[0]

    @property
    def plural(self) -> str:
        return self.value[1]

    @property
    def priority(self) -> int:
        return self.value[2]

    @property
    def is_raw(self) -> bool:
        return self in (Kind.RAW_FUNCTION, Kind.RAW_TYPE)


@dataclass(frozen=True, slots=True)
class Entry:
    kind: Kind
    name: str
    """What a user writes: ``send_message``, ``Message.reply``, ``filters.text``."""
    url: str
    summary: str = ""
    signature: str = ""
    """A Python signature, or a TL definition for the raw API."""
    aliases: tuple[str, ...] = ()
    """Other names to match on: an error's ID, a raw function's TL name."""
    doc: Docstring = field(default_factory=Docstring, compare=False)
    """The full documentation, for the article."""
    fields: tuple[Field, ...] = field(default=(), compare=False)
    """Parameters, attributes, members or TL fields: the article's table."""
    fields_title: str = "Parameters"
    usage: str = ""
    """A code snippet: how to import or call it."""
    keys: tuple[str, ...] = field(default=(), compare=False)
    """Normalized search keys, filled in by `Index`."""


# ---------------------------------------------------------------- introspection


def attribute_docs(obj: Any) -> dict[str, str]:
    """Attribute docstrings (a string literal right after an assignment) of
    a module or class, which ``__doc__`` can't reach: filters and enum
    members are documented this way."""
    try:
        source = textwrap.dedent(inspect.getsource(obj))
    except (OSError, TypeError):
        return {}
    body = ast.parse(source).body
    if inspect.isclass(obj) and body and isinstance(body[0], ast.ClassDef):
        body = body[0].body
    docs: dict[str, str] = {}
    for node, after in zip(body, body[1:], strict=False):
        if not (
            isinstance(after, ast.Expr)
            and isinstance(after.value, ast.Constant)
            and isinstance(after.value.value, str)
        ):
            continue
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target.id]
        else:
            continue
        for target in targets:
            docs[target] = summary_of(after.value.value)
    return docs


def _annotation(value: Any) -> str:
    return value if isinstance(value, str) else inspect.formatannotation(value)


def format_signature(func: Callable[..., Any], name: str) -> str:
    """``name(a: int, b: str = 'x') -> T``, with string annotations unquoted."""
    try:
        sig = inspect.signature(func)
    except (TypeError, ValueError):
        return f"{name}(...)"

    parts: list[str] = []
    star_done = False
    params = [p for p in sig.parameters.values() if p.name not in ("self", "cls")]
    for i, param in enumerate(params):
        if param.kind is param.KEYWORD_ONLY and not star_done:
            if not (i and params[i - 1].kind is param.VAR_POSITIONAL):
                parts.append("*")
            star_done = True
        if param.kind is param.VAR_POSITIONAL:
            star_done = True
        prefix = {param.VAR_POSITIONAL: "*", param.VAR_KEYWORD: "**"}.get(param.kind, "")
        text = prefix + param.name
        if param.annotation is not param.empty:
            text += f": {_annotation(param.annotation)}"
        if param.default is not param.empty:
            text += f" = {param.default!r}" if param.annotation is not param.empty else f"={param.default!r}"
        parts.append(text)
        if param.kind is param.POSITIONAL_ONLY and (
            i + 1 == len(params) or params[i + 1].kind is not param.POSITIONAL_ONLY
        ):
            parts.append("/")
    result = f"{name}({', '.join(parts)})"
    if sig.return_annotation is not sig.empty:
        result += f" -> {_annotation(sig.return_annotation)}"
    return result


def _typed_params(func: Callable[..., Any], doc: Docstring) -> tuple[Field, ...]:
    """The docstring's parameters, typed from the signature (oxigram's
    method docstrings leave the type out)."""
    try:
        params = inspect.signature(func).parameters
    except (TypeError, ValueError):
        return doc.params
    fields = []
    for item in doc.params:
        param = params.get(item.name.lstrip("*"))
        type_ = item.type
        if not type_ and param is not None and param.annotation is not param.empty:
            type_ = _annotation(param.annotation)
        fields.append(Field(item.name, type_, item.description))
    return tuple(fields)


def _unwrap(func: Any) -> Any:
    # oxigram wraps async methods so they can also be called synchronously
    return inspect.unwrap(func) if callable(func) else func


def _is_async(func: Any) -> bool:
    func = _unwrap(func)
    if inspect.iscoroutinefunction(func) or inspect.isasyncgenfunction(func):
        return True
    returns = str(getattr(func, "__annotations__", {}).get("return") or "")
    return "AsyncIterator" in returns or "AsyncGenerator" in returns


def _function_entry(kind: Kind, name: str, url: str, func: Any, **extra: Any) -> Entry:
    func = _unwrap(func)
    doc = docstring.parse(func.__doc__)
    prefix = "async def " if inspect.iscoroutinefunction(func) or inspect.isasyncgenfunction(func) else "def "
    return Entry(
        kind,
        name,
        url,
        summary_of(func.__doc__),
        prefix + format_signature(func, name),
        doc=doc,
        fields=_typed_params(func, doc),
        **extra,
    )


# ---------------------------------------------------------------- collectors


def _client_entries() -> Iterator[Entry]:
    from oxigram import Client, handlers

    for name, member in sorted(inspect.getmembers(Client)):
        if name.startswith("_"):
            continue
        if name.startswith("on_"):
            # the decorators are descriptors; their handler class has the docs
            handler_name = "".join(part.title() for part in name[3:].split("_")) + "Handler"
            handler = getattr(handlers, handler_name, None)
            doc = docstring.parse(getattr(handler, "__doc__", None))
            yield Entry(
                Kind.DECORATOR,
                f"Client.{name}",
                f"{DOCS}/updates/#{name}",
                summary_of(getattr(handler, "__doc__", None)),
                format_signature(member, f"@app.{name}"),
                aliases=(name, handler_name) if handler else (name,),
                doc=doc,
                fields=doc.params,
                usage=f"@app.{name}()\nasync def handler(client, update):\n    ...",
            )
        elif inspect.isfunction(member):
            yield _function_entry(
                Kind.METHOD, name, f"{DOCS}/client/{name}/", member, aliases=(f"Client.{name}",)
            )


_INTERNAL_TYPES = {"Object", "List"}


def _type_entries() -> Iterator[Entry]:
    from oxigram import types

    for name in sorted(getattr(types, "__all__", ())):
        cls = getattr(types, name, None)
        if name in _INTERNAL_TYPES or not inspect.isclass(cls):
            continue
        doc = docstring.parse(cls.__doc__)
        yield Entry(
            Kind.TYPE,
            name,
            f"{DOCS}/types/{name}/",
            summary_of(cls.__doc__),
            format_signature(cls, name),
            aliases=(f"types.{name}",),
            doc=doc,
            fields=doc.attributes or _typed_params(cls, doc),
            fields_title="Attributes" if doc.attributes else "Parameters",
            usage=f"from oxigram.types import {name}",
        )
        for attr, member in vars(cls).items():
            if attr.startswith("_") or not inspect.isfunction(member) or not _is_async(member):
                continue
            slug = f"{name}.{attr}"
            yield _function_entry(Kind.BOUND_METHOD, slug, f"{DOCS}/bound-methods/{slug}/", member)


def _enum_entries() -> Iterator[Entry]:
    from oxigram import enums

    for name, cls in sorted(vars(enums).items()):
        if (
            name.startswith("_")
            or not inspect.isclass(cls)
            or not issubclass(cls, enum.Enum)
            or not cls.__module__.startswith("oxigram.enums")
            or not len(cls)  # bases such as AutoName
        ):
            continue
        url = f"{DOCS}/enums/{name}/"
        member_docs = attribute_docs(cls)
        members = tuple(Field(m.name, repr(m.value), member_docs.get(m.name, "")) for m in cls)
        yield Entry(
            Kind.ENUM,
            name,
            url,
            summary_of(cls.__doc__),
            aliases=(f"enums.{name}",),
            doc=docstring.parse(cls.__doc__),
            fields=members,
            fields_title="Members",
            usage=f"from oxigram.enums import {name}",
        )
        for member in members:
            yield Entry(
                Kind.ENUM_MEMBER,
                f"{name}.{member.name}",
                f"{url}#oxigram.enums.{name}.{member.name}",
                member.description,
                f"{name}.{member.name} = {member.type}",
                usage=f"from oxigram.enums import {name}\n\n{name}.{member.name}",
            )


# What `&`, `|` and `~` build, plus a constant: never written by a bot.
_INTERNAL_FILTERS = {"AndFilter", "OrFilter", "InvertFilter", "CUSTOM_FILTER_NAME"}
# The only filters documented with an anchor of their own.
_ANCHORED_FILTERS = {"chat", "command", "create", "Filter", "regex", "user"}


def _filter_entries() -> Iterator[Entry]:
    from oxigram import filters

    docs = attribute_docs(filters)
    for name, value in sorted(vars(filters).items()):
        if name.startswith("_") or name in _INTERNAL_FILTERS:
            continue
        is_filter = isinstance(value, filters.Filter)
        defined_here = getattr(value, "__module__", None) == filters.__name__
        if not is_filter and not (defined_here and (inspect.isfunction(value) or inspect.isclass(value))):
            continue
        if not is_filter and name.endswith("_filter"):
            continue  # the predicate behind a ready-made filter
        url = f"{DOCS}/filters/" + (f"#oxigram.filters.{name}" if name in _ANCHORED_FILTERS else "")
        if is_filter:
            yield Entry(
                Kind.FILTER,
                f"filters.{name}",
                url,
                docs.get(name, ""),
                usage=f"@app.on_message(filters.{name})\nasync def handler(client, message):\n    ...",
            )
        else:
            yield _function_entry(Kind.FILTER, f"filters.{name}", url, value)


def _error_entries() -> Iterator[Entry]:
    from oxigram import errors, rpc_error

    for name, cls in sorted(vars(errors).items()):
        if name.startswith("_") or not inspect.isclass(cls) or not issubclass(cls, BaseException):
            continue
        if cls.__module__ == "builtins":
            continue
        module = "rpc_error" if getattr(rpc_error, name, None) is cls else "errors"
        error_id = vars(cls).get("ID")
        message = vars(cls).get("MESSAGE")
        code = getattr(cls, "CODE", None)
        fields = []
        if code:
            parent = next((b for b in cls.__mro__[1:] if "CODE" in vars(b)), None)
            fields.append(Field("Code", str(code), parent.__name__ if parent else ""))
        if error_id:
            fields.append(Field("ID", str(error_id), "the error as Telegram sends it"))
        yield Entry(
            Kind.ERROR,
            name,
            f"{DOCS}/errors/#oxigram.{module}.{name}",
            clean_rst(str(message)) if message else summary_of(cls.__doc__),
            f"[{code} {error_id}]" if code and error_id else str(error_id or ""),
            aliases=tuple(a for a in (error_id, f"errors.{name}") if a),
            doc=docstring.parse(cls.__doc__),
            fields=tuple(fields),
            fields_title="Details",
            usage=f"from oxigram.errors import {name}\n\ntry:\n    ...\nexcept {name} as e:\n    ...",
        )


_GUIDES = [
    ("Getting started", "", "oxigram's documentation home."),
    ("Coming from Pyrogram", "coming-from-pyrogram/", "Imports, the frozen compat packages, session files."),
    (
        "New in oxigram",
        "new-in-oxigram/",
        "Features past Pyrogram 2.0.106: topics, quotes, effects, stories…",
    ),
    ("Known divergences", "divergences/", "Where oxigram behaves differently from Pyrogram."),
    ("Handlers", "handlers/", "Registering handlers, groups and update propagation."),
    ("Client", "client/", "Client's constructor and every method by category."),
    ("Updates", "updates/", "Every kind of update, with its decorator and handler class."),
    ("Types", "types/", "Every type by category."),
    ("Bound methods", "bound-methods/", "The methods of Message, Chat, User and other types."),
    ("Enums", "enums/", "Every enumeration."),
    ("Filters", "filters/", "The built-in filters and how to write a custom one."),
    ("Errors", "errors/", "The exceptions oxigram raises, and every RPC error by code."),
]


def _guide_entries() -> Iterator[Entry]:
    for title, path, summary in _GUIDES:
        yield Entry(Kind.GUIDE, title, f"{DOCS}/{path}", summary)


def tl_definition(full: str, constructor_id: int, params: list[dict[str, Any]], ty: str) -> str:
    """The definition as written in a ``.tl`` file."""
    parts = [f"{full}#{constructor_id:08x}"]
    for param in params:
        flag = param.get("flag")
        parts.append(f"{param['name']}:{f'{flag[0]}.{flag[1]}?' if flag else ''}{param['ty']}")
    parts.append(f"= {ty}")
    return " ".join(parts)


def _raw_entries() -> Iterator[Entry]:
    try:
        from oxigram.raw import core
    except ImportError:
        log.warning("oxigram.raw is unavailable; raw API search disabled")
        return

    for category, kind, page in (
        ("functions", Kind.RAW_FUNCTION, "method"),
        ("types", Kind.RAW_TYPE, "constructor"),
    ):
        for namespace in [(), *core.namespaces(category)]:
            for class_name in core.class_names(category, namespace):
                cls = core.find_class(category, namespace, class_name)
                if cls is None:
                    continue
                tl_name = ".".join([*namespace, class_name[:1].lower() + class_name[1:]])
                ty = core.type_of(cls) or "?"
                python_path = ".".join(["raw", category, *namespace, class_name])
                params = tuple(
                    Field(
                        p["name"],
                        p["ty"],
                        f"optional ({p['flag'][0]}.{p['flag'][1]})" if p.get("flag") else "",
                    )
                    for p in cls.PARAMS
                    if p["ty"] != "#"
                )
                summary = (f"Returns {ty}." if kind is Kind.RAW_FUNCTION else f"A constructor of {ty}.") + (
                    f" {len(params)} parameters." if params else " No parameters."
                )
                usage = f"from oxigram.{'.'.join(python_path.split('.')[:-1])} import {class_name}"
                if kind is Kind.RAW_FUNCTION:
                    usage += f"\n\nresult = await app.invoke({class_name}(...))"
                yield Entry(
                    kind,
                    python_path,
                    f"{TL_DOCS}/{page}/{tl_name}",
                    summary,
                    tl_definition(tl_name, cls.ID, cls.PARAMS, ty),
                    aliases=(tl_name, ".".join([*namespace, class_name])),
                    fields=params,
                    usage=usage,
                )


COLLECTORS: list[Callable[[], Iterator[Entry]]] = [
    _client_entries,
    _type_entries,
    _enum_entries,
    _filter_entries,
    _error_entries,
    _guide_entries,
    _raw_entries,
]


def _keys(entry: Entry) -> tuple[str, ...]:
    names = [entry.name, *entry.aliases]
    # the last dotted part alone: "reply" for "Message.reply", "SendMessage"
    # for "raw.functions.messages.SendMessage"
    names += [name.rsplit(".", 1)[-1] for name in names if "." in name]
    return tuple(dict.fromkeys(normalize(n) for n in names if n))


@dataclass
class Index:
    entries: list[Entry]
    version: str = "?"
    layer: int | None = None

    @classmethod
    def build(cls) -> Index:
        entries: list[Entry] = []
        for collect in COLLECTORS:
            try:
                entries.extend(collect())
            except Exception:
                log.exception("collector %s failed; its entries are missing", collect.__name__)
        entries = [replace(e, keys=_keys(e)) for e in entries]

        layer = None
        try:
            from oxigram.raw import core

            layer = core.layer()
        except Exception:
            log.warning("could not read the raw API layer")
        return cls(entries, _oxigram_version(), layer)

    def counts(self) -> dict[Kind, int]:
        counts: dict[Kind, int] = {}
        for entry in self.entries:
            counts[entry.kind] = counts.get(entry.kind, 0) + 1
        return counts


def _oxigram_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("oxigram")
    except PackageNotFoundError:
        import oxigram

        return str(getattr(oxigram, "__version__", "?"))


_INDEX: Index | None = None


def get_index() -> Index:
    """The index, built on first use and shared by every plugin."""
    global _INDEX
    if _INDEX is None:
        _INDEX = Index.build()
    return _INDEX
