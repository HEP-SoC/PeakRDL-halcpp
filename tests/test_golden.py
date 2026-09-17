"""Regression: designs without parameter overrides must render byte-identically to
the goldens produced by unmodified peakrdl-halcpp 0.4.2 (tests/golden/)."""
import pytest

from conftest import FIXTURES, GOLDEN, export, read_tree, gxx_syntax_check, top_main

EXAMPLES = FIXTURES.parent.parent / "examples"

CASES = [
    # (golden dir, rdl file, top, export kwargs, top header)
    ("plain_design", FIXTURES / "plain_design.rdl", "plain_design", {}, "plain_design_hal.h"),
    ("plain_design_skip_buses", FIXTURES / "plain_design.rdl", "plain_design",
     {"skip_buses": True}, "plain_design_hal.h"),
    ("atxmega_spi", EXAMPLES / "atxmega_spi.rdl", None, {}, "atxmega_spi_hal.h"),
    ("regs_and_mem", EXAMPLES / "regs_and_mem.rdl", None, {}, "regs_and_mem_hal.h"),
]


@pytest.mark.parametrize("golden,rdl,top,kwargs,top_header", CASES, ids=[c[0] for c in CASES])
def test_byte_identical_to_0_4_2(tmp_path, golden, rdl, top, kwargs, top_header):
    out = export(rdl, tmp_path, top=top, **kwargs)
    expected = read_tree(GOLDEN / golden)
    actual = read_tree(out)
    assert sorted(actual) == sorted(expected), "set of generated headers changed"
    for name in expected:
        assert actual[name] == expected[name], f"{name} differs from the 0.4.2 golden"
    gxx_syntax_check(out, top_main(top_header))


def test_include_dir_is_the_packaged_runtime(tmp_path):
    """The copied include/ tree must be the packaged runtime headers."""
    import peakrdl_halcpp
    from pathlib import Path
    out = export(FIXTURES / "plain_design.rdl", tmp_path, top="plain_design")
    src = Path(peakrdl_halcpp.__file__).parent / "include"
    for header in src.glob("*.h"):
        assert (out / "include" / header.name).read_text() == header.read_text()
