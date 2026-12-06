"""Generated files are not source risk.

A minified bundle or a machine-generated geometry mirror is churn nobody
reviews - it will swamp the hotspot table and inflate bus factor in ways that
mean nothing. This module ignores them by default, supports a
``.gitpulseignore`` file in the repo root (one glob per line, ``#`` comments,
``!`` to un-ignore), and lets the CLI add more with ``--ignore``.

Matching is gitignore-ish: later rules win, and a rule starting with ``!``
un-ignores. A pattern containing a slash is matched against the whole
repo-relative path; anything else matches the basename.
"""

from __future__ import annotations

import re
from fnmatch import fnmatch
from pathlib import Path

DEFAULT_GENERATED_PATTERNS: tuple[str, ...] = (
    # lockfiles and tool-pinned dependency manifests
    "*.lock", "package-lock.json", "pnpm-lock.yaml", "go.sum", "composer.lock",
    # minified and sourcemapped assets
    "*.min.js", "*.min.css", "*.map",
    # test snapshots
    "*.snap",
    # protobuf / flatbuffers / gRPC generated sources
    "*.pb.go", "*_pb2.py", "*.g.dart", "*.designer.cs", "*.generated.cs",
    # conventional generated directories
    "**/generated/**", "**/__generated__/**", "**/gen/**",
    "**/vendor/**", "**/third_party/**",
    "**/dist/**", "**/build/**", "**/coverage/**", "**/htmlcov/**",
)

IGNORE_FILE = ".gitpulseignore"


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    out: list[str] = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "*":
            if pattern[i : i + 2] == "**":
                j = i + 2
                if j < len(pattern) and pattern[j] == "/":
                    out.append("(?:[^/]+/)*")     # zero or more whole directories
                    i = j + 1
                else:
                    out.append(".*")
                    i = j
            else:
                out.append("[^/]*")
                i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(ch))
            i += 1
    return re.compile("".join(out) + r"\Z")


def _compile_one(pattern: str):
    if pattern.endswith("/"):
        pattern += "**"
    if "/" in pattern or "**" in pattern:
        regex = _glob_to_regex(pattern)
        return lambda path: regex.match(path) is not None
    return lambda path: fnmatch(path.rsplit("/", 1)[-1], pattern)


class IgnoreSet:
    """Ordered ignore rules; later rules win. ``!`` un-ignores."""

    def __init__(self, patterns: list[str] | tuple[str, ...] = ()) -> None:
        self.rules: list[tuple[bool, str, object]] = []  # (negate, pattern, matcher)
        for raw in patterns:
            pattern = raw.strip()
            if not pattern or pattern.startswith("#"):
                continue
            negate = pattern.startswith("!")
            if negate:
                pattern = pattern[1:].strip()
            if pattern:
                self.rules.append((negate, pattern, _compile_one(pattern)))

    def ignored(self, path: str) -> bool:
        path = path.replace("\\", "/").lstrip("./")
        result = False
        for negate, _pattern, matcher in self.rules:
            if matcher(path):
                result = not negate
        return result


def load_gitpulseignore(repo: Path) -> list[str]:
    """Patterns from .gitpulseignore in the repo root (missing file is fine)."""
    path = Path(repo) / IGNORE_FILE
    if not path.is_file():
        return []
    try:
        return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.strip().startswith("#")]
    except OSError:
        return []


def default_patterns(include_generated: bool = False) -> list[str]:
    return [] if include_generated else list(DEFAULT_GENERATED_PATTERNS)
