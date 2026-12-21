# oxigrambot

A Telegram helper bot for [oxigram](https://oxigram.dev): search client methods,
types, bound methods, enums, filters, update decorators, errors and the raw API,
inline or with commands. Each result is a rich message (an article): the
signature, the description, a table of parameters or attributes, what it
returns and raises, an example, and a link to the docs.

It runs on oxigram and indexes the oxigram it runs on, so the results always
match that version. Links point at oxigram.dev's pages (raw functions and types
at Telegram's API docs).

## Usage

Inline, in any chat:

```
@oxigrambot send_message
@oxigrambot !t message        only types
@oxigrambot r: getHistory     only the raw API
```

Commands work with `/` or `!`, in private or in groups. Reply to someone's message
with one and the answer goes to them.

| Command | Searches |
| --- | --- |
| `/docs query` | everything (best match plus a few others) |
| `/m` `/t` `/bm` | client methods, types, bound methods |
| `/e` `/f` `/u` | enums and their members, filters, update decorators |
| `/err` | errors, by class name or ID (`FLOOD_WAIT_X`) |
| `/r` `/rf` `/rt` | raw API, raw functions, raw types |
| `/about` | the indexed oxigram version and counts |

Names match loosely: `sendmessage`, `send message` and `sendMessage` all find
`send_message`. Raw results only appear with a scope, or when nothing else matches.

## Running

```sh
cp .env.example .env   # fill in API_ID, API_HASH and BOT_TOKEN
uv sync
uv run oxigrambot
```

On start the bot sets up its own profile, so nothing needs doing in @BotFather
beyond creating it: inline mode and its placeholder, joining groups with privacy
mode on, the description and short description, the command list and the menu
button, and oxigram's logo as its profile photo. Each one is read first and only written when it differs. The values live
in `oxigrambot/settings.py`; set `BOT_NAME` to also set the display name, or
`APPLY_SETTINGS=0` to leave everything as it is.

## Development

```sh
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

- `oxigrambot/index.py`: builds the index by introspecting oxigram, using the
  same rules oxigram.dev uses for what gets a page.
- `oxigrambot/docstring.py`: splits oxigram's Google-style docstrings into
  parameters, returns, raises and examples.
- `oxigrambot/search.py`: scopes and ranking (no dependencies).
- `oxigrambot/render.py`: results as rich messages (headings, signature,
  parameter tables, example), plus a short HTML version as a fallback.
- `oxigrambot/settings.py`: the bot's own settings, applied on start.
- `oxigrambot/plugins/`: the handlers, loaded as smart plugins
  (`plugins=dict(root="oxigrambot.plugins")`): `start.py`, `about.py`,
  `search.py` (commands) and `inline.py`.

The profile photo, `oxigrambot/assets/profile.jpg`, is oxigram's `assets/logo.svg`
(copied next to it) on a padded background so it survives the circle crop:

```sh
rsvg-convert -w 480 -h 480 oxigrambot/assets/logo.svg -o /tmp/logo.png
magick -size 640x640 xc:'#FFF8F1' /tmp/logo.png -gravity center -composite \
  -strip -quality 95 oxigrambot/assets/profile.jpg
```

Telegram can't say which photo is set, so the bot keeps the hash of the one it
uploaded in `profile_photo.sha256` next to the session file and uploads again only
when the image changes.

## License

[MIT](LICENSE)
