"""The bot's own settings, applied on start: what @BotFather would set.

Each setting is read first and only written when it differs, so restarts
don't make needless requests. A step that fails is logged and skipped: the
bot runs either way.
"""

from __future__ import annotations

import hashlib
import logging
import os
from collections.abc import Awaitable, Callable
from pathlib import Path

from oxigram import Client
from oxigram.types import BotCommand, InputProfilePhotoStatic, MenuButtonCommands

log = logging.getLogger(__name__)

DESCRIPTION = (
    "Search oxigram's documentation: client methods, types, bound methods, enums, "
    "filters, update decorators, errors and the raw API.\n\n"
    "Use me inline in any chat: @{username} send_message\n"
    "or send /docs query here or in a group."
)
SHORT_DESCRIPTION = "Search oxigram's docs, inline or with /docs. oxigram.dev"
# oxigram's logo (assets/logo.svg) on a padded background, so it survives
# the circle crop
PROFILE_PHOTO = Path(__file__).parent / "assets" / "profile.jpg"
# Telegram can't tell which photo is set, so the hash of the last one
# uploaded is kept next to the session file
PHOTO_MARKER = "profile_photo.sha256"

INLINE_PLACEHOLDER = "Search oxigram docs… (!t types, !r raw)"

COMMANDS = [
    BotCommand("docs", "Search everything"),
    BotCommand("m", "Search client methods"),
    BotCommand("t", "Search types"),
    BotCommand("bm", "Search bound methods"),
    BotCommand("e", "Search enums"),
    BotCommand("f", "Search filters"),
    BotCommand("u", "Search update decorators"),
    BotCommand("err", "Search errors"),
    BotCommand("r", "Search the raw API"),
    BotCommand("about", "What's indexed"),
    BotCommand("help", "How to use this bot"),
]

# What set_my_settings takes, and the User attribute that reads it back.
BEHAVIOR = {
    # inline mode, with a hint in the input field
    "supports_inline_queries": ("supports_inline_queries", True),
    "inline_query_placeholder": ("inline_query_placeholder", INLINE_PLACEHOLDER),
    # usable in groups; privacy mode on: commands reach it, chatter doesn't
    "can_join_groups": ("can_join_groups", True),
    "can_read_all_group_messages": ("can_read_all_group_messages", False),
}


async def _step(name: str, apply: Callable[[], Awaitable[bool]]) -> None:
    try:
        if await apply():
            log.info("updated the bot's %s", name)
    except Exception:
        log.warning("could not update the bot's %s", name, exc_info=True)


async def apply_settings(app: Client) -> None:
    """Bring the bot's profile, commands and behavior in line with this file.

    ``BOT_NAME`` in the environment also sets the display name; left out, the
    name stays whatever @BotFather has.
    """
    me = app.me or await app.get_me()
    username = me.username or "oxigrambot"

    async def behavior() -> bool:
        changes = {
            arg: wanted for arg, (attr, wanted) in BEHAVIOR.items() if getattr(me, attr, None) != wanted
        }
        return bool(changes) and await app.set_my_settings(**changes)

    async def name() -> bool:
        wanted = os.environ.get("BOT_NAME", "").strip()
        return bool(wanted) and (await app.get_my_name()).name != wanted and await app.set_my_name(wanted)

    async def description() -> bool:
        wanted = DESCRIPTION.format(username=username)
        current = (await app.get_my_description()).description
        return current != wanted and await app.set_my_description(wanted)

    async def short_description() -> bool:
        current = (await app.get_my_short_description()).short_description
        return current != SHORT_DESCRIPTION and await app.set_my_short_description(SHORT_DESCRIPTION)

    async def commands() -> bool:
        current = [(c.command, c.description) for c in await app.get_bot_commands()]
        wanted = [(c.command, c.description) for c in COMMANDS]
        return current != wanted and await app.set_bot_commands(COMMANDS)

    async def menu_button() -> bool:
        current = await app.get_chat_menu_button()
        return not isinstance(current, MenuButtonCommands) and await app.set_chat_menu_button(
            menu_button=MenuButtonCommands()
        )

    async def profile_photo() -> bool:
        wanted = hashlib.sha256(PROFILE_PHOTO.read_bytes()).hexdigest()
        marker = Path(app.workdir) / PHOTO_MARKER
        if marker.is_file() and marker.read_text().strip() == wanted:
            return False
        done = await app.set_my_profile_photo(InputProfilePhotoStatic(str(PROFILE_PHOTO)))
        if done:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(wanted + "\n")
        return done

    await _step("settings", behavior)
    await _step("name", name)
    await _step("description", description)
    await _step("short description", short_description)
    await _step("commands", commands)
    await _step("menu button", menu_button)
    await _step("profile photo", profile_photo)
