"""Check that a bot's uv.lock agrees with botcore's on every package the two share.

Each repo (botcore, TDTbot, wit_bot) keeps its own tracked uv.lock, because a lock file belongs to one project.
What must not happen is the bots drifting apart from botcore, so that a shared package (discord.py, pytz,
pytest, ruff, ...) is tested at one version in botcore and run at another in a bot.  A bot compares its lock with
the one inside its botcore submodule, so bumping the submodule pin is what makes the bot's lock stale.

The module uses only the standard library, so a bot's test can import it without installing anything.

    python botcore/lockcheck.py                      # from a bot's root: uv.lock against botcore/uv.lock
    python botcore/lockcheck.py --bot-lock X --core-lock Y

Exit status is 0 when the locks agree, 1 when they do not (the message says which command fixes it), and 2 when a
lock file is missing.
"""

import argparse
import re
import sys
import tomllib
from pathlib import Path


def _normalize(name):
    """PEP 503 name normalization (uv already writes normalized names; this is for safety)"""
    return re.sub(r"[-_.]+", "-", name).lower()


def locked_versions(path):
    """{package name: {versions}} for a uv.lock, leaving out the project itself.

    A package can be locked at several versions when uv resolves for different Python versions or platforms.
    """
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for package in data.get("package", []):
        source = package.get("source", {})
        if "virtual" in source or "editable" in source:  # the project itself, not a dependency
            continue
        out.setdefault(_normalize(package["name"]), set()).add(package.get("version", ""))
    return out


def mismatches(bot_lock, core_lock):
    """[(name, bot versions, core versions)] for the packages in both locks that are locked at different versions"""
    bot, core = locked_versions(bot_lock), locked_versions(core_lock)
    return [(name, bot[name], core[name]) for name in sorted(bot.keys() & core.keys()) if bot[name] != core[name]]


def fix_command(found):
    """The command that moves the bot's lock to botcore's versions"""
    pins = " ".join(f"--upgrade-package '{name}=={min(core)}'" for name, _, core in found if len(core) == 1)
    return "uv lock " + pins if pins else "uv lock --upgrade"


def report(found):
    """A message saying what disagrees and how to fix it"""
    lines = [f"The bot's uv.lock disagrees with botcore's uv.lock on {len(found)} package(s):"]
    for name, bot, core in found:
        lines.append(f"  {name}: bot {', '.join(sorted(bot))} / botcore {', '.join(sorted(core))}")
    lines.append("To make the bot match botcore, run this in the bot's directory and commit uv.lock:")
    lines.append("  " + fix_command(found))
    lines.append("If botcore's lock is the one that is behind, run `uv lock --upgrade` in botcore first,")
    lines.append("then bump the pin.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--bot-lock", type=Path, default=Path("uv.lock"), help="the bot's lock file")
    parser.add_argument("--core-lock", type=Path, default=Path("botcore") / "uv.lock", help="botcore's lock file")
    args = parser.parse_args(argv)
    for path in (args.bot_lock, args.core_lock):
        if not path.is_file():
            print(f"lock file not found: {path}", file=sys.stderr)
            return 2
    found = mismatches(args.bot_lock, args.core_lock)
    if found:
        print(report(found), file=sys.stderr)
        return 1
    print(f"{args.bot_lock} agrees with {args.core_lock} on every shared package")
    return 0


if __name__ == "__main__":
    sys.exit(main())
