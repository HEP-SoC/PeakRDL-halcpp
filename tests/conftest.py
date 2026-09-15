"""Shared helpers for the peakrdl-halcpp test-suite.

Every test exports a SystemRDL fixture into a temporary directory, optionally
compiles a ``main.cpp`` against it with ``g++ -std=c++17 -fsyntax-only`` and
inspects the generated headers.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

import pytest
from systemrdl import RDLCompiler

from peakrdl_halcpp import HalExporter

TESTS_DIR = Path(__file__).parent
FIXTURES = TESTS_DIR / "fixtures"
GOLDEN = TESTS_DIR / "golden"

GXX = shutil.which("g++")


def compile_rdl(rdl_files, top: Optional[str] = None, incdirs=()):
    """Compiles and elaborates RDL files; returns the top AddrmapNode."""
    rdlc = RDLCompiler()
    for f in rdl_files:
        rdlc.compile_file(str(f), incl_search_paths=[str(d) for d in incdirs])
    return rdlc.elaborate(top_def_name=top).top


def export(rdl_files, outdir, top: Optional[str] = None, incdirs=(), **kwargs) -> Path:
    """Runs the halcpp exporter on the given RDL files. Returns ``outdir``."""
    if isinstance(rdl_files, (str, Path)):
        rdl_files = [rdl_files]
    node = compile_rdl(rdl_files, top, incdirs)
    HalExporter().export(node=node, outdir=str(outdir), **kwargs)
    return Path(outdir)


def generated_headers(outdir: Path) -> List[str]:
    """Sorted list of generated ``*_hal.h`` file names (runtime ``include/`` excluded)."""
    return sorted(p.name for p in Path(outdir).glob("*.h"))


def read_tree(root: Path) -> Dict[str, str]:
    """Maps relative header path -> content for every ``*.h`` outside ``include/``."""
    return {p.name: p.read_text() for p in sorted(Path(root).glob("*.h"))}


_CLASS_RE = re.compile(r"^\s*class\s+([A-Za-z_][A-Za-z0-9_]*)\b[^;]*$", re.MULTILINE)


def class_names(text: str) -> List[str]:
    """All class definitions in a header, in order (enum helper classes included)."""
    return _CLASS_RE.findall(text)


def assert_no_duplicate_classes(text: str, path=""):
    names = class_names(text)
    dupes = sorted({n for n in names if names.count(n) > 1})
    assert not dupes, f"duplicate class definitions in {path}: {dupes}"


def gxx_syntax_check(outdir: Path, main_cpp: str, extra_flags=()):
    """Compiles ``main_cpp`` (source text) with ``-I outdir``; fails the test on error."""
    if GXX is None:
        pytest.skip("g++ not available")
    src = Path(outdir) / "main.cpp"
    src.write_text(main_cpp)
    cmd = [GXX, "-std=c++17", "-fsyntax-only", "-Wall", "-Wno-int-to-pointer-cast",
           f"-I{outdir}", *extra_flags, str(src)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0, f"g++ failed:\n{' '.join(cmd)}\n{res.stderr}"
    return res


def top_main(top_header: str, body: str = "") -> str:
    """A minimal main.cpp including the top header, with an optional body run inside
    a function so that every template referenced gets instantiated."""
    return f'#include "{top_header}"\n#include <type_traits>\n\nvoid touch() {{\n{body}\n}}\n\nint main() {{ touch(); return 0; }}\n'
