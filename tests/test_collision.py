"""Same-named local definitions (upstream issue #21) and unresolvable collisions."""
import pytest

from conftest import FIXTURES, export, read_tree, class_names, assert_no_duplicate_classes, gxx_syntax_check, top_main, compile_rdl
from peakrdl_halcpp.halnode import HalAddrmapNode, HalBaseNode
from peakrdl_halcpp.typeregistry import TypeRegistry, HalTypeCollisionError


def test_issue_21_same_reg_name_in_two_regfiles(tmp_path):
    out = export(FIXTURES / "collision.rdl", tmp_path, top="collision_top")
    text = read_tree(out)["collision_top_hal.h"]
    assert_no_duplicate_classes(text)
    names = class_names(text)
    # differing definitions escalate to scoped names
    assert "RF_A__CTRL" in names and "RF_B__CTRL" in names
    assert "CTRL" not in names
    assert "static RF_A__CTRL<0x0, 1, TYPE> ctrl;" in text
    assert "static RF_B__CTRL<0x0, 8, TYPE> ctrl;" in text
    # identical definitions share one plain class
    assert names.count("SAME") == 1
    assert text.count("static SAME<0x0, 1, TYPE> same;") == 2
    gxx_syntax_check(out, top_main("collision_top_hal.h", """
    using T = COLLISION_TOP_HAL<0>;
    static_assert(decltype(T::b.ctrl.st)::get_width() == 4);
    static_assert(decltype(T::a.ctrl.en)::get_width() == 1);
    """))


def test_unresolvable_collision_raises(monkeypatch):
    """If the scoped names collide as well, the exporter must fail loudly instead
    of emitting two classes with the same name."""
    top = HalAddrmapNode(compile_rdl([FIXTURES / "collision.rdl"], "collision_top"))
    monkeypatch.setattr(HalBaseNode, "scoped_type_key", property(lambda self: self.base_type_key))
    with pytest.raises(HalTypeCollisionError) as exc:
        TypeRegistry(top)
    assert "ctrl" in str(exc.value)
    assert "collision_top.a.ctrl" in str(exc.value)
    assert "collision_top.b.ctrl" in str(exc.value)
    assert "--per-instance" in str(exc.value)


def test_per_instance_never_collides(tmp_path):
    out = export(FIXTURES / "collision.rdl", tmp_path, top="collision_top", per_instance=True)
    text = read_tree(out)["collision_top_hal.h"]
    assert_no_duplicate_classes(text)
    assert {"A__CTRL", "B__CTRL", "C__SAME", "D__SAME", "A", "B"} <= set(class_names(text))
    gxx_syntax_check(out, top_main("collision_top_hal.h"))
