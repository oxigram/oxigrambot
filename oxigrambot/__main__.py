"""Run the bot: ``python -m oxigrambot`` (or the ``oxigrambot`` script).

Configuration comes from the environment, or a ``.env`` file in the working
directory: ``BOT_TOKEN``, ``API_ID`` and ``API_HASH`` (from my.telegram.org),
plus the optional ``SESSION_DIR`` (default ``./sessions``), ``LOG_LEVEL``,
``BOT_NAME`` (a display name to set) and ``APPLY_SETTINGS`` (``0`` to leave
the bot's profile and settings alone, see `oxigrambot.settings`).
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

from oxigram import Client, idle

from .index import get_index
from .settings import apply_settings

log = logging.getLogger("oxigrambot")


def load_dotenv(path: Path = Path(".env")) -> None:
    """``KEY=value`` lines into the environment; real variables win."""
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} is not set (see .env.example)")
    return value


async def run() -> None:
    # built before connecting, so the first query doesn't wait for it
    index = get_index()
    counts = ", ".join(f"{n} {k.plural.lower()}" for k, n in index.counts().items())
    log.info("indexed oxigram %s (layer %s): %s", index.version, index.layer, counts)

    app = Client(
        "oxigrambot",
        api_id=int(_required("API_ID")),
        api_hash=_required("API_HASH"),
        bot_token=_required("BOT_TOKEN"),
        workdir=os.environ.get("SESSION_DIR", "sessions"),
        plugins=dict(root="oxigrambot.plugins"),
    )

    async with app:
        if os.environ.get("APPLY_SETTINGS", "1") != "0":
            await apply_settings(app)
        log.info("running as @%s", app.me.username if app.me else "?")
        await idle()


def main() -> None:
    load_dotenv()
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(run())


if __name__ == "__main__":
    main()
