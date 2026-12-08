# CHANGELOG -- fleet-ci

All notable changes to this project will be documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Added (2026-12-08)

- **Text damage guard** (`scripts/check-text-damage.py`, step in `hybrid.yml` and
  `python.yml`): fails CI when files changed by the push/PR contain control
  characters left by PowerShell eating backtick escapes, mojibake (UTF-8 read as
  cp1252), literal `\u2014` text, or CR CR LF / CR-only line endings. Only changed
  files are checked, so existing leftovers do not turn CI red. Repos list files
  that contain such bytes on purpose in `.text-damage-ignore` (one glob per line).
  Local use: `python scripts/check-text-damage.py --staged`.
  Background: a 2026-12-07 scan found this damage in 120 of 379 repos.


### Added (2026-08-28)

- **`scripts/competitor-scan.ps1`** -- new standalone script (not a CI
  workflow, invoked manually). Scans the official MCP registry
  (registry.modelcontextprotocol.io) for a keyword, fetches every matching
  competitor's README from GitHub, extracts Highlights/Features/Tools/
  Comparison/Why sections via regex, and writes a consolidated markdown
  scaffold comparing them against one of our own repos' README. Pure
  data-gathering -- no LLM calls, no judgment on what's worth borrowing.
  First real run: `godot` keyword against `godot-mcp`, 12 registry entries
  and 11 competitor README fetches in ~3 seconds. Output feeds a manual
  (or Claude-assisted) "filch list" review -- see the godot-mcp competitive
  scan note in fleet memory for the first one done this way.
  - Known gotcha fixed during build: PowerShell's `Where-Object` returns a
    bare object (not a 1-element array) when exactly one match exists, so
    `.Count` on that result silently returns `$null`. Fixed by wrapping
    filtered results in `@(...)`.
