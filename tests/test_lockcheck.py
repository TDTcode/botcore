import subprocess
import sys
from pathlib import Path

from .. import lockcheck

LOCK = """version = 1
requires-python = ">=3.11"

[[package]]
name = "{root}"
version = "0.1.0"
source = {{ virtual = "." }}

{packages}
"""


def write_lock(path, root, **versions):
    """A minimal uv.lock; a package given a list of versions is locked once per version"""
    packages = []
    for name, vs in versions.items():
        for v in [vs] if isinstance(vs, str) else vs:
            source = '{ registry = "https://pypi.org/simple" }'
            packages.append(f'[[package]]\nname = "{name}"\nversion = "{v}"\nsource = {source}\n')
    path.write_text(LOCK.format(root=root, packages="\n".join(packages)))
    return path


def test_locked_versions_skips_the_project_itself(tmp_path):
    lock = write_lock(tmp_path / "uv.lock", "tdtbot", pytz="2026.5", numpy="2.0.0")
    assert lockcheck.locked_versions(lock) == {"pytz": {"2026.5"}, "numpy": {"2.0.0"}}


def test_names_are_normalized(tmp_path):
    lock = tmp_path / "uv.lock"
    package = '[[package]]\nname = "Pytest_Asyncio"\nversion = "1"\nsource = { registry = "r" }'
    lock.write_text(LOCK.format(root="x", packages=package))
    assert lockcheck.locked_versions(lock) == {"pytest-asyncio": {"1"}}


def test_agreement_ignores_packages_only_one_side_has(tmp_path):
    bot = write_lock(tmp_path / "bot.lock", "tdtbot", pytz="2026.5", numpy="2.0.0")
    core = write_lock(tmp_path / "core.lock", "botcore", pytz="2026.5", gitpython="3.1.0")
    assert lockcheck.mismatches(bot, core) == []


def test_different_versions_are_reported(tmp_path):
    bot = write_lock(tmp_path / "bot.lock", "tdtbot", pytz="2026.6", humanize="4.16.0", numpy="2.0.0")
    core = write_lock(tmp_path / "core.lock", "botcore", pytz="2026.5", humanize="4.16.0")
    assert lockcheck.mismatches(bot, core) == [("pytz", {"2026.6"}, {"2026.5"})]


def test_a_package_locked_at_several_versions_must_match_as_a_set(tmp_path):
    bot = write_lock(tmp_path / "bot.lock", "tdtbot", numpy=["1.0", "2.0"])
    core = write_lock(tmp_path / "core.lock", "botcore", numpy=["2.0"])
    assert [m[0] for m in lockcheck.mismatches(bot, core)] == ["numpy"]


def test_report_names_the_packages_and_the_fix(tmp_path):
    bot = write_lock(tmp_path / "bot.lock", "tdtbot", pytz="2026.6")
    core = write_lock(tmp_path / "core.lock", "botcore", pytz="2026.5")
    text = lockcheck.report(lockcheck.mismatches(bot, core))
    assert "pytz: bot 2026.6 / botcore 2026.5" in text
    assert "uv lock --upgrade-package 'pytz==2026.5'" in text


def test_main_exit_codes(tmp_path, capsys):
    bot = write_lock(tmp_path / "bot.lock", "tdtbot", pytz="2026.5")
    core = write_lock(tmp_path / "core.lock", "botcore", pytz="2026.5")
    args = ["--bot-lock", str(bot), "--core-lock", str(core)]
    assert lockcheck.main(args) == 0
    write_lock(bot, "tdtbot", pytz="2026.6")
    assert lockcheck.main(args) == 1
    assert "pytz" in capsys.readouterr().err
    assert lockcheck.main(["--bot-lock", str(tmp_path / "missing.lock"), "--core-lock", str(core)]) == 2


def test_runs_as_a_script(tmp_path):
    """Bots may run it as `python botcore/lockcheck.py`, outside any package"""
    lock = write_lock(tmp_path / "uv.lock", "botcore", pytz="2026.5")
    script = Path(lockcheck.__file__)
    command = [sys.executable, str(script), "--bot-lock", str(lock), "--core-lock", str(lock)]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
