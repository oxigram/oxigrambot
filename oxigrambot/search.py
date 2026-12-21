"""Ranking a query against the index.

No dependencies: names are compared after normalization (case and
separators removed, so ``sendmessage``, ``send message`` and ``sendMessage``
all find ``send_message``), from exact match down to fuzzy similarity.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from .index import Entry, Index, Kind
from .text import normalize

# Short prefixes that narrow a search to some kinds: "!t message", "m: send"
SCOPES: dict[str, tuple[Kind, ...]] = {
    "m": (Kind.METHOD,),
    "t": (Kind.TYPE,),
    "b": (Kind.BOUND_METHOD,),
    "bm": (Kind.BOUND_METHOD,),
    "e": (Kind.ENUM, Kind.ENUM_MEMBER),
    "f": (Kind.FILTER,),
    "d": (Kind.DECORATOR,),
    "u": (Kind.DECORATOR,),
    "err": (Kind.ERROR,),
    "g": (Kind.GUIDE,),
    "r": (Kind.RAW_FUNCTION, Kind.RAW_TYPE),
    "rf": (Kind.RAW_FUNCTION,),
    "rt": (Kind.RAW_TYPE,),
}

# Everything but the raw API, which is large and drowns the rest: it shows
# up with a scope, or when nothing else matches well.
DEFAULT_KINDS = tuple(k for k in Kind if k not in (Kind.RAW_FUNCTION, Kind.RAW_TYPE))

# "!t message", "/t message" or "t: message"
_SCOPE_RE = re.compile(r"^(?:[!/](?P<a>[a-z]+)\s+|(?P<b>[a-z]+):\s*)(?P<rest>.*)$", re.S | re.I)


@dataclass(frozen=True, slots=True)
class Query:
    text: str
    kinds: tuple[Kind, ...] | None
    """None: no scope given."""


def parse_query(raw: str) -> Query:
    """Split an optional scope prefix off a query."""
    raw = raw.strip()
    match = _SCOPE_RE.match(raw)
    if match:
        scope = (match.group("a") or match.group("b")).lower()
        if scope in SCOPES:
            return Query(match.group("rest").strip(), SCOPES[scope])
    # a bare scope ("!t", "t:") lists that scope
    bare = raw.lstrip("!/").removesuffix(":").lower()
    if bare in SCOPES and raw.lower() != bare:
        return Query("", SCOPES[bare])
    return Query(raw, None)


def score(query: str, keys: tuple[str, ...]) -> float:
    """0 (no match) to 100 (exact), for a normalized query against an
    entry's normalized keys."""
    best = 0.0
    for key in keys:
        if not key:
            continue
        if key == query:
            return 100.0
        if key.startswith(query):
            s = 90.0 - min(20.0, (len(key) - len(query)) * 0.5)
        elif query in key:
            s = 70.0 - min(20.0, (len(key) - len(query)) * 0.5)
        else:
            ratio = SequenceMatcher(None, query, key).ratio()
            s = ratio * 60.0 if ratio >= 0.6 else 0.0
        best = max(best, s)
    return best


def _token_score(tokens: list[str], keys: tuple[str, ...]) -> float:
    """Every word of a multi-word query found in one key: "send photo" in
    ``sendphoto``, ``sendphotoalbum``..."""
    for key in keys:
        if all(t in key for t in tokens):
            return 65.0 - min(20.0, (len(key) - sum(map(len, tokens))) * 0.5)
    return 0.0


def search(index: Index, raw_query: str, limit: int = 50) -> list[Entry]:
    query = parse_query(raw_query)
    kinds = query.kinds or DEFAULT_KINDS
    pool = [e for e in index.entries if e.kind in kinds]

    if not query.text:
        return sorted(pool, key=lambda e: (e.kind.priority, e.name.lower()))[:limit]

    needle = normalize(query.text)
    tokens = [normalize(t) for t in re.split(r"[\s_.]+", query.text) if normalize(t)]
    if not needle:
        return []

    def rank(entries: list[Entry]) -> list[tuple[float, Entry]]:
        ranked = []
        for entry in entries:
            s = score(needle, entry.keys)
            if len(tokens) > 1:
                s = max(s, _token_score(tokens, entry.keys))
            if s > 0:
                ranked.append((s, entry))
        return ranked

    ranked = rank(pool)
    # nothing good outside the raw API: look there too
    if query.kinds is None and (not ranked or max(s for s, _ in ranked) < 70):
        ranked += rank([e for e in index.entries if e.kind not in kinds])

    ranked.sort(key=lambda pair: (-pair[0], pair[1].kind.priority, len(pair[1].name), pair[1].name))
    return [entry for _, entry in ranked[:limit]]
