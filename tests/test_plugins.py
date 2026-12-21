from __future__ import annotations

from oxigram import Client


def test_plugins_load() -> None:
    app = Client("plugins-test", api_id=1, api_hash="0" * 32, bot_token="1:x", in_memory=True)
    # help, about, search commands and inline mode
    assert app.load_plugins(dict(root="oxigrambot.plugins")) == 4
