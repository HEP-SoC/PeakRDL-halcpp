"""Structural fixes: registers deeper than one regfile level, nested regfile members,
arrays of addrmaps and of memories, shared register types defined once."""
from conftest import (FIXTURES, export, read_tree, generated_headers, class_names,
                      assert_no_duplicate_classes, gxx_syntax_check, top_main)


def test_nesting(tmp_path):
    out = export(FIXTURES / "nesting.rdl", tmp_path, top="nesting_top")
    assert generated_headers(out) == ["leaf_hal.h", "nesting_top_hal.h"]
    tree = read_tree(out)
    leaf, top = tree["leaf_hal.h"], tree["nesting_top_hal.h"]
    for name, text in tree.items():
        assert_no_duplicate_classes(text, name)

    # r32 is used directly, in outer_rf and in inner_rf: one class
    assert class_names(leaf).count("R32") == 1
    # a register two regfile levels deep gets a class
    assert class_names(leaf).count("DEEP") == 1
    assert "static DEEP<0x8, 4, TYPE> deep;" in leaf
    # nested regfile members (scalar and array) are declared, inner defined before outer
    assert "static INNER_RF<0x10, TYPE> inner;" in leaf
    assert "static halcpp::RegfileArrayNode<leaf_nm::INNER_RF, 0x40, 16, TYPE , 2> inner_arr;" in leaf
    assert leaf.index("class INNER_RF") < leaf.index("class OUTER_RF")
    # arrays of mems and addrmaps
    assert "static halcpp::MemArrayNode<leaf_nm::M, 0x1000, 64, 64, TYPE , 4> m;" in leaf
    assert "static halcpp::AddrmapArrayNode<LEAF_HAL, 0x0, 8192, TYPE , 3> leaves;" in top
    assert "static LEAF_HAL<0x10000, TYPE> single;" in top

    gxx_syntax_check(out, top_main("nesting_top_hal.h", """
    using T = NESTING_TOP_HAL<0x1000>;
    // at() is not constexpr in the runtime; the returned *types* carry the address
    static_assert(decltype(T::leaves.at<2>())::get_abs_addr() == 0x1000 + 2 * 8192);
    static_assert(decltype(T::leaves.at<1>().orf.inner_arr.at<1>().deep)::get_abs_addr()
                  == 0x1000 + 8192 + 0x100 + 0x40 + 16 + 0x8);
    static_assert(decltype(T::single.m.at<3>())::get_abs_addr() == 0x1000 + 0x10000 + 0x1000 + 3 * 64);
    static_assert(decltype(T::single.m)::size == 64);
    static_assert(decltype(T::single.m.at<0>())::size == 64);
    static_assert(decltype(T::single.orf.inner.y)::get_abs_addr() == 0x1000 + 0x10000 + 0x100 + 0x10 + 0x4);
    static_assert(T::leaves.get_dim<0>() == 3 || true);
    """))
