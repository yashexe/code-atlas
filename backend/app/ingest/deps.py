"""Import extraction and in-repo resolution for Python and JS/TS.

Produces the file-level dependency graph. Imports that don't resolve to a repo
file are recorded as external (packages, stdlib)."""
import posixpath
import re

PY_IMPORT_RE = re.compile(r"^\s*import\s+([\w.]+(?:\s*,\s*[\w.]+)*)", re.M)
PY_FROM_RE = re.compile(r"^\s*from\s+(\.*[\w.]*)\s+import\s+", re.M)
JS_IMPORT_RE = re.compile(
    r"""(?:import|export)\s+(?:[\w*\s{},$]+\s+from\s+)?['"]([^'"]+)['"]"""
    r"""|require\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|import\(\s*['"]([^'"]+)['"]\s*\)"""
)

JS_EXTENSIONS = [".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte"]


def extract_targets(language: str | None, text: str) -> list[str]:
    """Raw import specs. Python: dotted names ('' prefix dots preserved for
    relative imports). JS/TS: module specifiers as written."""
    targets: list[str] = []
    if language == "python":
        for m in PY_IMPORT_RE.finditer(text):
            for name in m.group(1).split(","):
                targets.append(name.strip())
        for m in PY_FROM_RE.finditer(text):
            targets.append(m.group(1))
    elif language in ("javascript", "typescript"):
        for m in JS_IMPORT_RE.finditer(text):
            spec = m.group(1) or m.group(2) or m.group(3)
            if spec:
                targets.append(spec)
    # de-dup preserving order
    seen: set[str] = set()
    out = []
    for t in targets:
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def build_python_index(paths: list[str]) -> dict[str, str]:
    """Map dotted module names → file path. Each file is registered from the
    repo root and also with its first path segment stripped, which covers
    src/-layout and packages-in-subdirectory repos."""
    index: dict[str, str] = {}

    def register(dotted: str, path: str) -> None:
        index.setdefault(dotted, path)

    for path in paths:
        if not path.endswith(".py"):
            continue
        parts = path[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if not parts:
            continue
        register(".".join(parts), path)
        if len(parts) > 1:
            register(".".join(parts[1:]), path)
    return index


def resolve_python(src_path: str, target: str, index: dict[str, str]) -> str | None:
    if target.startswith("."):
        level = len(target) - len(target.lstrip("."))
        rest = target.lstrip(".")
        base = src_path.rsplit("/", 1)[0] if "/" in src_path else ""
        for _ in range(level - 1):
            base = base.rsplit("/", 1)[0] if "/" in base else ""
        dotted_base = base.replace("/", ".") if base else ""
        dotted = f"{dotted_base}.{rest}".strip(".") if rest else dotted_base
    else:
        dotted = target
    # longest-prefix match: import a.b.c may refer to module a/b/c.py or a/b.py
    parts = dotted.split(".")
    while parts:
        hit = index.get(".".join(parts))
        if hit:
            # a hit on the source itself is a self-reference, not a dependency —
            # stop rather than fall through to the parent package
            return hit if hit != src_path else None
        parts.pop()
    return None


def resolve_js(src_path: str, spec: str, fileset: set[str]) -> str | None:
    if spec.startswith("@/"):  # common alias for src/
        spec = "src/" + spec[2:]
        base = ""
    elif spec.startswith("."):
        base = src_path.rsplit("/", 1)[0] if "/" in src_path else ""
    else:
        return None  # bare specifier: external package
    candidate = posixpath.normpath(posixpath.join(base, spec))
    if candidate.startswith(".."):
        return None
    options = [candidate]
    options += [candidate + ext for ext in JS_EXTENSIONS]
    options += [posixpath.join(candidate, "index" + ext) for ext in JS_EXTENSIONS]
    for opt in options:
        if opt in fileset and opt != src_path:
            return opt
    return None


def extract_dependencies(
    files: dict[str, tuple[str | None, str]],
) -> list[tuple[str, str | None, str]]:
    """files: {path: (language, text)} → [(src_path, dst_path | None, raw_target)]."""
    fileset = set(files.keys())
    py_index = build_python_index(list(fileset))
    edges: list[tuple[str, str | None, str]] = []
    for path, (language, text) in files.items():
        for target in extract_targets(language, text):
            if language == "python":
                dst = resolve_python(path, target, py_index)
            elif language in ("javascript", "typescript"):
                dst = resolve_js(path, target, fileset)
            else:
                dst = None
            edges.append((path, dst, target))
    return edges
