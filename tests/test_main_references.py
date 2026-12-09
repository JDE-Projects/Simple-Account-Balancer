"""The launcher's exit path only runs when the real window closes, so tests
never execute it, and it swallows every error so shutdown can't be blocked.
Check statically that every backup and platform helper it names exists."""

import ast
import pathlib

from app import platform_win
from app.services import backup

MAIN = pathlib.Path(__file__).resolve().parent.parent / "simple_account_balancer.py"


def _attributes_used(module_name):
    tree = ast.parse(MAIN.read_text(encoding="utf-8"))
    return {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == module_name
    }


def test_main_backup_calls_exist():
    used = _attributes_used("backup")
    assert "_run_automatic_backup" in used
    missing = sorted(name for name in used if not hasattr(backup, name))
    assert missing == []


def test_main_platform_calls_exist():
    used = _attributes_used("platform_win")
    assert used
    missing = sorted(name for name in used if not hasattr(platform_win, name))
    assert missing == []
