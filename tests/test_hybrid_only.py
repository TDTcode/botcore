"""Only hybrid (or slash) commands: no old-style prefix-only text commands.

A command that exists only as ``tdt$thing`` cannot be found in Discord's slash picker, so every command is a hybrid
command (``commands.hybrid_command`` / ``hybrid_group``) or a plain slash command (``app_commands``).
"""

import ast
import pathlib

from discord.ext import commands

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEXT_ONLY_DECORATORS = {"command", "group"}
TEXT_ONLY_RECEIVERS = {"commands", "bot"}  # commands.command(...), bot.command(...), commands.group(...), ...
ALLOWED = {"help"}  # discord.py's own help command


def text_only_decorators(path):
    """(line, source) of each ``commands.command(...)``-style call in a file."""
    tree = ast.parse(path.read_text(), filename=str(path))
    return [
        (node.lineno, f"{node.func.value.id}.{node.func.attr}")
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in TEXT_ONLY_DECORATORS
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in TEXT_ONLY_RECEIVERS
    ]


def test_the_checker_finds_old_style_commands(tmp_path):
    sample = tmp_path / "cog.py"
    sample.write_text(
        "@commands.command()\nasync def a(ctx): ...\n"
        "@commands.group(invoke_without_command=True)\nasync def b(ctx): ...\n"
        "@commands.hybrid_command()\nasync def c(ctx): ...\n"
        "d = commands.command(name='d')(func)\n"
    )
    assert [line for line, _ in text_only_decorators(sample)] == [1, 3, 7]


def test_no_source_file_declares_an_old_style_command():
    sources = [p for p in ROOT.rglob("*.py") if "tests" not in p.parts and ".venv" not in p.parts]
    assert sources
    found = {str(p.relative_to(ROOT)): text_only_decorators(p) for p in sources}
    assert {k: v for k, v in found.items() if v} == {}


async def test_every_loaded_command_is_hybrid(make_bot):
    bot = make_bot()
    await bot.load_cogs()
    assert bot.failed_cogs == {}
    assert bot.cogs  # the shared cogs did load
    text_only = [
        c.qualified_name
        for c in bot.walk_commands()
        if not isinstance(c, (commands.HybridCommand, commands.HybridGroup)) and c.qualified_name not in ALLOWED
    ]
    assert text_only == []
