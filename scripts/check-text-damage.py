"""Fail when changed text files carry write-path damage.

Catches the three corruption classes found fleet-wide on 2026-12-07:
  * control characters left by PowerShell eating backtick escapes inside
    double-quoted strings (`a `b `f `v `e `0 -> BEL BS FF VT ESC NUL, `r -> CR)
  * mojibake: UTF-8 read back as cp1252 (a dash turning into "a-euro-quote")
  * literal "\\u2014" text and CR CR LF / CR-only line endings

Only files changed against a base are checked, so existing leftovers never
turn CI red; new damage does. Paths listed (glob) in .text-damage-ignore at the
repo root are skipped, for files that contain such bytes on purpose.

Usage:
  python check-text-damage.py --base <sha>     # CI: files changed since sha
  python check-text-damage.py --staged         # local pre-commit check
  python check-text-damage.py FILE [FILE...]   # explicit files
Exit 1 when damage is found, 0 otherwise.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

TEXT_EXT = {
    ".md", ".txt", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".rs", ".toml", ".json",
    ".yaml", ".yml", ".ps1", ".psm1", ".html", ".css", ".scss", ".sh", ".bat", ".cmd", ".ini",
    ".cfg", ".svelte", ".vue", ".go", ".cs", ".xml", ".gd", ".lua", ".sql",
}
LOG_EXT = {".txt", ".log", ".sh"}  # ANSI colour codes are tolerated here
NAMES = {"\x00": "NUL (`0)", "\x07": "BEL (`a)", "\x08": "BS (`b)", "\x0b": "VT (`v)",
         "\x0c": "FF (`f)", "\x1b": "ESC (`e)", "\r": "CR (`r)"}
CONTROL = re.compile(r"[\x00\x07\x08\x0b\x0c]|\x1b(?!\[)|\r(?![\n])")
ANSI = re.compile(r"\x1b\[")
MOJIBAKE = re.compile(
    "[ÂÃâð][\u0080-¿ŒœŠšŸŽž"
    "ƒˆ˜–—‘-„†-•…‰‹›"
    "€™]"
)
EMDASH_LITERAL = re.compile(r"\\u2014")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def changed_files(base: str | None, staged: bool) -> list[str]:
    if staged:
        out = git("diff", "--cached", "--name-only", "--diff-filter=ACMR")
    elif base and set(base) != {"0"}:
        subprocess.run(["git", "fetch", "-q", "--depth=1", "origin", base], capture_output=True)
        out = git("diff", "--name-only", "--diff-filter=ACMR", base, "HEAD")
        if not out.strip() and not git("cat-file", "-t", base).strip():
            print(f"text-damage: base {base} unavailable, checking HEAD commit only")
            out = git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD")
    else:
        out = git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD")
    return [p for p in out.splitlines() if p]


def ignored(path: str) -> bool:
    f = Path(".text-damage-ignore")
    if not f.exists():
        return False
    pats = [ln.strip() for ln in f.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]
    return any(fnmatch.fnmatch(path, pat) for pat in pats)


def check(path: str) -> list[tuple[int, str]]:
    ext = os.path.splitext(path)[1].lower()
    if ext not in TEXT_EXT or ignored(path) or not os.path.isfile(path):
        return []
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            return [(1, "UTF-16 encoded; write text files as UTF-8")]
        return []
    problems: list[tuple[int, str]] = []
    if "\r\r\n" in text:
        problems.append((text.count("\n", 0, text.index("\r\r\n")) + 1, "CR CR LF line endings"))
    elif "\r" in text and "\n" not in text:
        problems.append((1, "CR-only line endings"))
    else:
        for m in CONTROL.finditer(text):
            if m.group() == "\r" and m.end() == len(text):
                continue
            line = text.count("\n", 0, m.start()) + 1
            nxt = text[m.end():m.end() + 12].split("\n")[0]
            problems.append((line, f"control char {NAMES[m.group()]} before '{nxt}'"))
            if len(problems) > 20:
                break
    if ext not in LOG_EXT and ANSI.search(text) and ext in {".md", ".json", ".yaml", ".yml", ".toml"}:
        line = text.count("\n", 0, ANSI.search(text).start()) + 1
        problems.append((line, "ANSI colour codes (pasted terminal output)"))
    for m in MOJIBAKE.finditer(text):
        line = text.count("\n", 0, m.start()) + 1
        problems.append((line, f"mojibake '{m.group()}' (UTF-8 read as cp1252)"))
        break
    if ext in {".md", ".txt"}:
        for m in EMDASH_LITERAL.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            problems.append((line, "literal \\u2014 text"))
            break
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args()
    files = a.files or changed_files(a.base, a.staged)
    bad = 0
    gha = os.environ.get("GITHUB_ACTIONS") == "true"
    for path in files:
        for line, msg in check(path):
            bad += 1
            if gha:
                print(f"::error file={path},line={line}::text damage: {msg}")
            else:
                print(f"{path}:{line}: {msg}")
    print(f"text-damage: {len(files)} file(s) checked, {bad} problem(s)")
    if bad:
        print("Fix: never write file content through double-quoted PowerShell strings or "
              "@\"...\"@ here-strings; use @'...'@, file tools, or Python with explicit UTF-8.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
