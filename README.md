# botcore

Shared foundation for the TDT Discord bots ([TDTbot](https://github.com/TDTcode/TDTbot),
[wit_bot](https://github.com/TDTcode/wit_bot)): a `BotCore` base class, a `CoreCog`
base class, configuration, storage, git self-update and a shared `__main__` runner.

Requires Python >= 3.11 and discord.py >= 2.4 (discord.py 1.x is not supported).

## How it is used

botcore lives **inside a bot's package directory** as `<bot>/botcore/` and is imported
relatively, so the bot's self-update (`git pull`) and module reload keep working:

```python
# <bot>/bot.py
import discord
from . import param
from .botcore import BotCore


class MainBot(BotCore):
    activity_name = "your suggestions"
    activity_type = discord.ActivityType.listening

    @classmethod
    def default_config(cls):
        return param.rc
```

```python
# <bot>/param.py  (data only: ids and defaults)
from pathlib import Path
from .botcore.config import Config

rc = Config(
    {"admin_role_ids": [123], "home_guild_id": 456, "ignore_list": ["lfg"]}, root=Path(__file__).parent, name="tdt"
)
```

```python
# <bot>/__main__.py
from .botcore.runner import run

run(__package__)
```

Run it as before, from the parent directory: `python -m <bot>` (`-h` for options).
**Keep every import inside the core relative**, so it works from any `<bot>/botcore/`
(and as plain `botcore` for its own tests).

## Adding botcore to a bot

botcore is its own repository: <https://github.com/TDTcode/botcore>
(`git@github.com:TDTcode/botcore.git`, branch `main`). A bot uses it as a git submodule at
`<bot>/botcore/`; from the bot's repository root:

```sh
git submodule add ../botcore.git botcore
```

The relative URL resolves next to the bot's own remote. Clone a bot with
`git clone --recurse-submodules`, or run `git submodule update --init` in an existing
checkout. A bot pins one specific botcore commit; to take a newer one, update the
submodule (`git -C botcore pull`) and commit the changed pointer in the bot repository.
The bot's self-update takes care of the rest: `GitManager.update()` ends with
`git submodule update --init --recursive`.

## What is in the box

| Module | What it gives you |
|---|---|
| `bot.py` | `BotCore(commands.Bot)`: overridable `make_intents()` (least privilege by default), `make_activity()`, `default_config()`; cogs loaded once in `setup_hook`; `bot_check` (DM-safe), `find_channel`, `get_or_fetch_user`, `is_admin`, `home_guild()`, `restart_time()`; `emoji_roles`; `git` (`GitManager`) |
| `cog.py` | `CoreCog` (`after_ready()` hook, `channel()`, `role()`, `log_channel`) and `AdminCog` (admin-only `cog_check`) |
| `config.py` | `Config` (callable dict: `rc('key', default)`; layered defaults, json file, token from CLI/env/file) and `Paths` (`config`, `data`, `users`, `logs`; `BOT_DATA_DIR` moves mutable state out of the checkout) |
| `storage.py` | `DataContainer`, `UserConfig`, `PermaDict`, `IntPermaDict` (formats unchanged; json written atomically) |
| `emoji_roles.py` | react-for-a-role (`bot.enroll_emoji_role(...)`, enabled with `emoji_roles_enabled = True`) |
| `git_manage.py` | `GitManager`: `update()` (fetch + **rebase** onto upstream, then submodule sync; returns an `UpdateResult`), `head()`, `rollback(sha)`, `log_items()`, `last_updated()` |
| `runner.py` | the shared `__main__`: argparse, restart loop, update + purge-and-reimport, rollback of a failed update, hand-over of log-channel notices |
| `helpers.py`, `async_helpers.py` | `find_channel`, `find_role`, time helpers, `split_send`, `admin_check`, `parse_payload`, ... |
| `log_init.py`, `reloader.py` | logging set-up; recursive package reload |
| `cogs/` | shared cogs: `git_tools`, `admin_tools`, `debugging`, `privacy` |
| `testing.py` | helpers for bot tests: `make_bot`, `add_guild`, `assert_least_privilege` |

### Self-update and the log channel

The runner updates the bot's checkout between runs: `git fetch`, then `git rebase` onto the
upstream branch (independent of the host's `pull.rebase` setting), then a submodule sync.
Local commits on a deployed checkout are replayed on top of the new upstream commits.
If the new code fails to import, the checkout is rolled back (`git reset --keep`) and the
old code runs again. Nothing is destroyed: a conflicting rebase is aborted, and a tracked file with
uncommitted edits makes the update fail instead of being overwritten.

The bot tells you in its **log channel** (config `log_channel`, normally `debugging`) when an
update rebased local commits (with their old hashes), failed, or was rolled back. Plain
fast-forward updates are not announced; the reboot message already lists new commits.
The update happens while no bot is connected, so the runner passes the text to the next bot
(`MainBot(notices=[...])`), which posts it once it is ready. The `git_pull` and
`reload_cogs pull` commands announce right away through `bot.pull_code()`. Use
`await bot.announce(text)` for your own messages to that channel.

### Class attributes on `BotCore`

| Attribute | Default | Meaning |
|---|---|---|
| `activity_name` / `activity_type` | `None` / `playing` | presence |
| `sync_app_commands` | `False` | sync the app-command tree once at start-up (the shared cogs' commands are all hybrid: they only show up as slash commands after a sync) |
| `emoji_roles_enabled` | `False` | handle raw reactions with `bot.emoji_roles` |
| `core_cogs` | `git_tools, admin_tools, debugging, privacy` | shared cogs to load (after the bot's own) |
| `exclude_cogs` | `()` | cog module names (own or shared) not to load |
| `call_legacy_async_init` | `False` | call `cog._async_init()` once on first ready (cogs not yet ported to `after_ready`) |
| `reissue_delay` | `1` | seconds before announcing "Reboot complete." |

### Config keys the core reads

`cmd_prefix` (default derived from `name`: `WIT$ Wit$ wit$`), `ignore_list`, `log_channel`,
`admin_role_ids` (top-role ids that count as admin), `home_guild_id`, `channel_aliases`
(optional name->id mapping for `find_channel`), `privacy_url` / `privacy_file`,
`emoji_debug_user`, `config_file`, `token_file`, `logfile`, `timezone`, `event_reminders`, `visual_log_level`
(lowest level logged, to the console and the log file; default `20` = INFO, `25` = quieter, `10` = debug).

Token lookup: `-t` (file or literal) > `<NAME>_TOKEN` / `DISCORD_TOKEN` env > `config/token.txt`.

### Cogs: bot-specific vs shared

Cogs are discovered with `pkgutil` from `<package>.cogs` (modules starting with `_` are
skipped). The bot's own cogs load first, then the shared ones. A bot cog module with the
same name as a shared one (e.g. `admin_tools.py`) replaces it; a command-name collision
costs the shared cog (logged, listed in `bot.failed_cogs`), never the bot's own.
A cog that fails to load is logged and skipped.

```python
# <bot>/cogs/hello.py
from discord.ext import commands
from ..botcore import CoreCog


class Hello(CoreCog):
    async def after_ready(self):  # replaces on_ready + sleep(5) + _async_init
        await self.log_channel.send("hello is up")

    @commands.hybrid_command()  # works as `<prefix>hi` and, once the tree is synced, as `/hi`
    async def hi(self, ctx):
        await ctx.send("hi")


async def setup(bot):
    await bot.add_cog(Hello(bot))
```

## Timezones

Nothing in the core's *logic* depends on the server's timezone. The convention: **a naive `datetime` is naive UTC**
(`helpers.epoch`, the argument of `wait_until`, the values `int_time` works on), and aware
datetimes are used as they are, so `helpers.localize(dt)` only ever attaches UTC to a naive value; it never reads
the host's local time. discord.py 2 hands out aware UTC datetimes (`message.created_at`). Use
`datetime.datetime.now(datetime.UTC)` (aware), never `datetime.now()` or the deprecated `datetime.utcnow()` (there is no
`helpers.utcnow()` any more), and convert to a *named* timezone
(`parse_timezone(...)`, the `timezone` config key) only for display and scheduling. **The one deliberate exception is the log file:** `%(asctime)s` in `logs/<name>.log` is the server's local time
(`log_init.LocalTimeFormatter`), so the log reads like the machine's clock. `tests/test_timezones.py` runs the
helpers under several host timezones (`TZ` + `time.tzset()`, including half-hour offsets and both hemispheres' DST),
and CI runs the whole suite a second time with `TZ=Pacific/Auckland`.

## Tests

From this directory, with [uv](https://docs.astral.sh/uv/) (see [Development](#development)):

```sh
uv sync
uv run pytest
```

`pyproject.toml` puts the parent directory on `sys.path`, so `import botcore` works.
Use `botcore.testing` in a bot's own tests:

```python
from .botcore import testing

bot = testing.make_bot(MainBot)
testing.assert_least_privilege(bot, members=True)  # TDT; wit: members=False
```

## Development

Dependencies are locked in `uv.lock`. From this directory:

```sh
uv sync                      # install the locked dependencies, including the dev tools
uv run pytest                # tests
uv run ruff check .          # lint (rules, 120-character lines)
uv run ruff format .         # optional: reformat; not enforced, CI only runs `ruff check`
```

All of this is configured in `pyproject.toml`. CI (`.github/workflows/ci.yml`) runs the lint
check, and the tests on Python 3.11-3.13. Formatting is not enforced.

**One Ruff to rule them all, One Ruff to find them, One Ruff to bring them all and in the darkness lint them:
botcore, wit_bot and TDTbot.** [`ruff-shared.toml`](ruff-shared.toml) holds the rules, line length, format style and
minimum Ruff version; botcore's `pyproject.toml` extends it, and each bot's `.ruff.toml`
does `extend = "botcore/ruff-shared.toml"` (botcore is a submodule at `<bot>/botcore/`) and adds only what is specific
to that repo. Change a shared rule here and bump the pin in the bots. A bot that still has old violations lists them
in its own `.ruff.toml` as a per-file baseline (`extend-per-file-ignores`, see wit_bot's), so CI enforces the full rule
set on new code while the old code is paid down file by file. Note that path patterns in the shared file resolve
relative to *it*, so keep it free of repo-specific paths (a basename pattern such as `__init__.py` is fine).

**`git blame`:** the repo-wide reformat is listed in `.git-blame-ignore-revs`, so GitHub's blame view
skips it automatically. Git does not carry config over in a clone, so enable it once per clone to get
the same locally:

```sh
git config blame.ignoreRevsFile .git-blame-ignore-revs
```

(Don't set this globally: `git blame` fails in any repo that lacks the file.)

## Compatibility rule

Different bots will run different pins of botcore. A change must stay backward compatible
for one release: add a deprecation shim (e.g. `bot._emoji_dm_targets`) instead of a breaking
rename. Bump `__version__` in `__init__.py` when behaviour changes.
