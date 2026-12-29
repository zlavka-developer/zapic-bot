"""Поиск строк для перевода в коде бота (используется тестом каталогов).

- keys(): все тексты из _("..."), plural(n, "...", "...", "...") и plural_word(...) — то, что
  должно быть в каталогах uk и en;
- untranslated(): русские строки, которые попадут к пользователю мимо _() — их быть не должно.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "bot"
CYR = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]")
PLACEHOLDER = re.compile(r"\{(\w+)\}")

TRANSLATE_FUNCS = {"_", "variants"}
PLURAL_FUNCS = {"plural", "plural_word", "_p"}
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical",
               "search", "match", "fullmatch", "compile", "sub"}  # и регулярные выражения
# русский здесь — данные или исходник перевода, а не текст для показа как есть
SKIP_FILES = {"locales/en.py", "locales/uk.py", "salon.py", "emoji.py",
              "config.py", "db.py"}  # ошибки настройки — для разработчика
SKIP_NAMES = {"SCHEMA", "TIMEZONES", "DEMO_NAMES", "WEEKDAYS_SHORT", "WEEKDAYS_FULL", "MONTHS_GEN",
              "MONTHS_SHORT", "LANG_NAMES", "SETTINGS_LABEL", "_LATIN", "_RU_KEYS",
              "_MONTHS", "_WEEKDAYS", "_NEAR", "_MONEY", "_HOUR", "_NOISE", "_TITLES", "_LETTERS",  # слова, которые ищем в заметках
              "PAGES"}  # условия (bot/legal.py) написаны сразу на трёх языках


def _files() -> list[Path]:
    return sorted(p for p in ROOT.rglob("*.py") if str(p.relative_to(ROOT)) not in SKIP_FILES)


def _func_name(call: ast.Call) -> str | None:
    f = call.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return None


def _docstrings(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                ids.add(id(body[0].value))
    return ids


def _walk(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return tree, _docstrings(tree)


def keys() -> dict[str, list[str]]:
    """Ключ каталога -> где используется."""
    found: dict[str, list[str]] = {}
    for path in _files():
        tree, _doc = _walk(path)
        rel = str(path.relative_to(ROOT))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = _func_name(node)
            if name in TRANSLATE_FUNCS and node.args and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                found.setdefault(node.args[0].value, []).append(f"{rel}:{node.lineno}")
            elif name in PLURAL_FUNCS and len(node.args) >= 4 and all(
                    isinstance(a, ast.Constant) and isinstance(a.value, str) for a in node.args[1:4]):
                key = "|".join(a.value for a in node.args[1:4])
                found.setdefault(key, []).append(f"{rel}:{node.lineno}")
    return found


def untranslated() -> list[str]:
    problems = []
    for path in _files():
        tree, docs = _walk(path)
        rel = str(path.relative_to(ROOT))
        allowed: set[int] = set(docs)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = _func_name(node)
                inside = []
                if name in TRANSLATE_FUNCS and node.args:
                    inside = [node.args[0]]
                elif name in PLURAL_FUNCS:
                    inside = node.args[1:4]
                elif name in LOG_METHODS:   # логи и регулярки — не текст для пользователя
                    inside = list(node.args)
                for a in inside:
                    allowed.update(id(x) for x in ast.walk(a))
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(t, ast.Name) and t.id in SKIP_NAMES for t in targets) and node.value is not None:
                    allowed.update(id(x) for x in ast.walk(node.value))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and CYR.search(node.value):
                if id(node) not in allowed:
                    problems.append(f"{rel}:{node.lineno}: {node.value[:70]!r}")
    return problems


def placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER.findall(text))


if __name__ == "__main__":
    import sys
    bad = untranslated()
    print("\n".join(bad))
    print(f"\n{len(bad)} непереведённых строк, {len(keys())} ключей", file=sys.stderr)
