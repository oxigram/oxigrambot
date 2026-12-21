from __future__ import annotations

import asyncio
from types import SimpleNamespace

from oxigram.types import BotCommand, MenuButtonCommands, MenuButtonDefault

from oxigrambot import settings


class FakeClient:
    """Answers the getters, records the setters."""

    def __init__(self, workdir, **current) -> None:
        self.workdir = workdir
        self.me = SimpleNamespace(username="oxigrambot", **current.pop("me", {}))
        self.current = current
        self.calls: dict[str, object] = {}

    def _set(self, name):
        async def setter(*args, **kwargs):
            self.calls[name] = kwargs or args
            return True

        return setter

    def __getattr__(self, name):
        if name.startswith("set_"):
            return self._set(name)
        raise AttributeError(name)

    async def get_my_name(self):
        return SimpleNamespace(name=self.current.get("name", ""))

    async def get_my_description(self):
        return SimpleNamespace(description=self.current.get("description", ""))

    async def get_my_short_description(self):
        return SimpleNamespace(short_description=self.current.get("short_description", ""))

    async def get_bot_commands(self):
        return self.current.get("commands", [])

    async def get_chat_menu_button(self):
        return self.current.get("menu", MenuButtonDefault())


def test_fresh_bot_gets_everything(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("BOT_NAME", "oxigram docs")
    app = FakeClient(tmp_path)
    asyncio.run(settings.apply_settings(app))
    assert set(app.calls) == {
        "set_my_settings",
        "set_my_name",
        "set_my_description",
        "set_my_short_description",
        "set_bot_commands",
        "set_chat_menu_button",
        "set_my_profile_photo",
    }
    assert app.calls["set_my_settings"] == {
        "supports_inline_queries": True,
        "inline_query_placeholder": settings.INLINE_PLACEHOLDER,
        "can_join_groups": True,
        "can_read_all_group_messages": False,
    }


def test_configured_bot_is_left_alone(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("BOT_NAME", raising=False)
    # the photo uploaded last time
    asyncio.run(settings.apply_settings(FakeClient(tmp_path)))
    app = FakeClient(
        tmp_path,
        me={attr: wanted for attr, wanted in settings.BEHAVIOR.values()},
        description=settings.DESCRIPTION.format(username="oxigrambot"),
        short_description=settings.SHORT_DESCRIPTION,
        commands=[BotCommand(c.command, c.description) for c in settings.COMMANDS],
        menu=MenuButtonCommands(),
    )
    asyncio.run(settings.apply_settings(app))
    assert app.calls == {}


def test_a_failing_step_does_not_stop_the_rest(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("BOT_NAME", raising=False)
    app = FakeClient(tmp_path)

    async def broken():
        raise RuntimeError("no")

    app.get_my_description = broken
    asyncio.run(settings.apply_settings(app))
    assert "set_my_description" not in app.calls
    assert "set_bot_commands" in app.calls


def test_texts_fit_telegram_limits() -> None:
    assert len(settings.DESCRIPTION.format(username="x" * 32)) <= 512
    assert len(settings.SHORT_DESCRIPTION) <= 120
    assert len(settings.COMMANDS) <= 100
    for command in settings.COMMANDS:
        assert 1 <= len(command.command) <= 32 and 1 <= len(command.description) <= 256


def test_a_new_photo_is_uploaded_again(tmp_path) -> None:
    (tmp_path / settings.PHOTO_MARKER).write_text("an older photo\n")
    app = FakeClient(tmp_path)
    asyncio.run(settings.apply_settings(app))
    assert "set_my_profile_photo" in app.calls
    assert (tmp_path / settings.PHOTO_MARKER).read_text().strip() != "an older photo"


def test_profile_photo_ships_with_the_package() -> None:
    assert settings.PROFILE_PHOTO.read_bytes()[:3] == b"\xff\xd8\xff"  # a JPEG
