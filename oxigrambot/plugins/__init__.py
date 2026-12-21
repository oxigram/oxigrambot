"""The bot's handlers, loaded as smart plugins (``plugins=dict(root=...)``).

Each module registers its handlers with the class-level decorators
(``@Client.on_message(...)``), which `Client.load_plugins` picks up.
"""
