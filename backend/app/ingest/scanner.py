"""Worktree scanner: language detection, LOC, and lightweight symbol extraction
(classes/functions) via per-language regexes. Deliberately heuristic — precise
enough for the map; tree-sitter replaces this internally at M1 without schema
changes."""
import os
import re
from dataclasses import dataclass, field

EXT_LANGUAGE = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript",
    ".cjs": "javascript", ".ts": "typescript", ".tsx": "typescript", ".go": "go",
    ".rb": "ruby", ".java": "java", ".kt": "kotlin", ".rs": "rust", ".c": "c",
    ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".cc": "cpp", ".cs": "csharp",
    ".php": "php", ".swift": "swift", ".scala": "scala", ".sh": "shell",
    ".sql": "sql", ".html": "html", ".css": "css", ".scss": "css",
    ".md": "markdown", ".json": "json", ".yaml": "yaml", ".yml": "yaml",
    ".toml": "toml", ".proto": "proto", ".tf": "terraform", ".vue": "vue",
    ".svelte": "svelte",
}

SKIP_DIRS = {
    ".git", "node_modules", "vendor", "dist", "build", ".venv", "venv",
    "__pycache__", "target", ".next", ".nuxt", "coverage", ".idea", ".vscode",
    "third_party", ".tox", "eggs", ".mypy_cache", ".pytest_cache",
}

MAX_FILE_BYTES = 1_500_000
MAX_SYMBOLS_PER_FILE = 200

SYMBOL_PATTERNS: dict[str, list[tuple[re.Pattern, str]]] = {
    "python": [
        (re.compile(r"^class\s+(\w+)", re.M), "class"),
        (re.compile(r"^(?:async\s+)?def\s+(\w+)", re.M), "function"),
        (re.compile(r"^\s+(?:async\s+)?def\s+(\w+)", re.M), "method"),
    ],
    "javascript": [
        (re.compile(r"^\s*(?:export\s+)?(?:default\s+)?class\s+(\w+)", re.M), "class"),
        (re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)", re.M), "function"),
        (re.compile(r"^\s*(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s+)?(?:\([^)]*\)|\w+)\s*=>", re.M), "function"),
    ],
    "go": [
        (re.compile(r"^func\s+(?:\([^)]+\)\s+)?(\w+)", re.M), "function"),
        (re.compile(r"^type\s+(\w+)\s+struct", re.M), "class"),
    ],
    "ruby": [
        (re.compile(r"^\s*class\s+(\w+)", re.M), "class"),
        (re.compile(r"^\s*def\s+([\w?!]+)", re.M), "function"),
    ],
    "java": [
        (re.compile(r"^\s*(?:public|private|protected)?\s*(?:abstract\s+|final\s+)?(?:class|interface|enum|record)\s+(\w+)", re.M), "class"),
    ],
    "rust": [
        (re.compile(r"^\s*(?:pub\s+)?fn\s+(\w+)", re.M), "function"),
        (re.compile(r"^\s*(?:pub\s+)?(?:struct|enum|trait)\s+(\w+)", re.M), "class"),
    ],
}
SYMBOL_PATTERNS["typescript"] = SYMBOL_PATTERNS["javascript"]


@dataclass
class ScannedFile:
    path: str
    language: str | None
    loc: int
    symbols: list = field(default_factory=list)  # [(name, kind, line)]


def detect_language(path: str) -> str | None:
    _, ext = os.path.splitext(path)
    return EXT_LANGUAGE.get(ext.lower())


def extract_symbols(language: str | None, text: str) -> list[tuple[str, str, int]]:
    patterns = SYMBOL_PATTERNS.get(language or "")
    if not patterns:
        return []
    symbols: list[tuple[str, str, int]] = []
    seen: set[tuple[str, str]] = set()
    for pattern, kind in patterns:
        for m in pattern.finditer(text):
            name = m.group(1)
            if (name, kind) in seen:
                continue
            seen.add((name, kind))
            line = text.count("\n", 0, m.start()) + 1
            symbols.append((name, kind, line))
            if len(symbols) >= MAX_SYMBOLS_PER_FILE:
                return symbols
    return symbols


def scan_worktree(repo_dir: str) -> list[ScannedFile]:
    results: list[ScannedFile] = []
    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for fname in files:
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, repo_dir).replace(os.sep, "/")
            try:
                size = os.path.getsize(full)
                if size > MAX_FILE_BYTES:
                    continue
                with open(full, "rb") as f:
                    raw = f.read()
                if b"\x00" in raw[:8000]:  # binary
                    continue
                text = raw.decode("utf-8", errors="replace")
            except OSError:
                continue
            language = detect_language(rel)
            loc = sum(1 for ln in text.splitlines() if ln.strip())
            results.append(
                ScannedFile(
                    path=rel,
                    language=language,
                    loc=loc,
                    symbols=extract_symbols(language, text),
                )
            )
    return results
