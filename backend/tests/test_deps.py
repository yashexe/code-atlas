from app.ingest.deps import (
    build_python_index,
    extract_dependencies,
    extract_targets,
    resolve_js,
    resolve_python,
)

PY_SOURCE = """
import os, sys
import pkg.utils
from pkg.models import Thing
from . import sibling
from ..shared import helper

def f():
    pass
"""

TS_SOURCE = """
import React from 'react'
import { thing } from './lib/thing'
import * as helpers from '../helpers'
export { x } from './x'
const lazy = import('./lazy')
const legacy = require('./legacy')
"""


def test_extract_python_targets():
    targets = extract_targets("python", PY_SOURCE)
    assert "os" in targets and "sys" in targets
    assert "pkg.utils" in targets
    assert "pkg.models" in targets
    assert "." in targets
    assert "..shared" in targets


def test_extract_ts_targets():
    targets = extract_targets("typescript", TS_SOURCE)
    assert "react" in targets
    assert "./lib/thing" in targets
    assert "../helpers" in targets
    assert "./x" in targets
    assert "./lazy" in targets
    assert "./legacy" in targets


def test_python_resolution():
    paths = ["pkg/__init__.py", "pkg/utils.py", "pkg/models.py", "pkg/sub/mod.py",
             "src/app/main.py", "src/app/db.py"]
    index = build_python_index(paths)
    assert resolve_python("pkg/sub/mod.py", "pkg.utils", index) == "pkg/utils.py"
    # longest-prefix: import pkg.models.Thing style still hits pkg/models.py
    assert resolve_python("pkg/sub/mod.py", "pkg.models.Thing", index) == "pkg/models.py"
    # relative import from sibling
    assert resolve_python("pkg/sub/mod.py", "..utils", index) == "pkg/utils.py"
    # src-layout: 'app.db' resolves even though files live under src/
    assert resolve_python("src/app/main.py", "app.db", index) == "src/app/db.py"
    # external stays unresolved
    assert resolve_python("pkg/utils.py", "numpy", index) is None
    # never self-resolve
    assert resolve_python("pkg/utils.py", "pkg.utils", index) is None


def test_js_resolution():
    fileset = {"src/a.ts", "src/lib/thing.ts", "src/helpers/index.ts", "src/x.tsx"}
    assert resolve_js("src/a.ts", "./lib/thing", fileset) == "src/lib/thing.ts"
    assert resolve_js("src/lib/thing.ts", "../helpers", fileset) == "src/helpers/index.ts"
    assert resolve_js("src/a.ts", "./x", fileset) == "src/x.tsx"
    assert resolve_js("src/a.ts", "react", fileset) is None
    assert resolve_js("src/a.ts", "@/lib/thing", fileset) == "src/lib/thing.ts"


def test_extract_dependencies_combined():
    files = {
        "src/a.ts": ("typescript", "import {b} from './b'\nimport React from 'react'"),
        "src/b.ts": ("typescript", "export const b = 1"),
        "app/main.py": ("python", "from app.util import x"),
        "app/util.py": ("python", "x = 1"),
    }
    edges = extract_dependencies(files)
    resolved = {(s, d) for s, d, _ in edges if d}
    assert ("src/a.ts", "src/b.ts") in resolved
    assert ("app/main.py", "app/util.py") in resolved
    external = [(s, raw) for s, d, raw in edges if d is None]
    assert ("src/a.ts", "react") in external
