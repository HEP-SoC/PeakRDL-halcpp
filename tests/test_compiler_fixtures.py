"""Parameterization tests on the SystemRDL compiler's own test designs
(tests/fixtures/compiler/, copied from systemrdl-compiler test/rdl_src/)."""
import re

import pytest

from conftest import (FIXTURES, export, read_tree, class_names, assert_no_duplicate_classes,
                      gxx_syntax_check, top_main)

COMPILER = FIXTURES / "compiler"


def field(text, cls, name):
    """Returns (low, high, access) of field ``name`` in class ``cls``."""
    m = re.search(r"class %s\b.*?\n    };" % cls, text, re.DOTALL)
    assert m, f"class {cls} not found"
    f = re.search(r"static halcpp::(Field\w+)<(\d+), (\d+), TYPE> %s;" % name, m.group(0))
    assert f, f"field {name} not found in {cls}"
    return int(f.group(2)), int(f.group(3)), f.group(1)


def constexpr(text, cls, name):
    m = re.search(r"class %s\b.*?\n    };" % cls, text, re.DOTALL)
    assert m, f"class {cls} not found"
    c = re.search(r"static constexpr (\S+) %s = (.+);" % name, m.group(0))
    assert c, f"constexpr {name} not found in {cls}"
    return c.group(1), c.group(2)


def test_parameters_rdl_one_reg_class_per_parameterization(tmp_path):
    out = export(COMPILER / "parameters.rdl", tmp_path, top="myAmap")
    text = read_tree(out)["myamap_hal.h"]
    names = class_names(text)
    assert {"MYREG", "MYREG_SIZE_10", "MYREG_SIZE_8_SHARED_F"} <= set(names)
    assert_no_duplicate_classes(text)
    # per-parameterization field ranges (data[SIZE-1])
    assert field(text, "MYREG", "data") == (0, 30, "FieldRW")
    assert field(text, "MYREG_SIZE_10", "data") == (0, 14, "FieldRW")
    assert field(text, "MYREG_SIZE_8_SHARED_F", "data") == (0, 6, "FieldRW")
    # constexpr parameter members
    assert constexpr(text, "MYREG", "SIZE") == ("uint32_t", "32")
    assert constexpr(text, "MYREG_SIZE_10", "SIZE") == ("uint32_t", "16")
    assert constexpr(text, "MYREG_SIZE_8_SHARED_F", "SHARED") == ("bool", "false")
    assert constexpr(text, "MYREG", "SHARED") == ("bool", "true")
    # two mem parameterizations with distinct SIZE template arguments
    assert "FIXED_MEM<0x4000, 16384, TYPE> mem32;" in text
    assert "FIXED_MEM_WORD_SIZE_40_MEMORY_SIZE_40000<0x8000, 32768, TYPE> mem64;" in text
    assert constexpr(text, "FIXED_MEM_WORD_SIZE_40_MEMORY_SIZE_40000", "word_size") == ("uint32_t", "64")
    # array of the default parameterization reuses the same class
    assert "RegArrayNode<myAmap_nm::MYREG, 0x4, 31, 4, TYPE , 8> reg32_arr;" in text

    gxx_syntax_check(out, top_main("myamap_hal.h", """
    using T = MYAMAP_HAL<0>;
    static_assert(decltype(T::reg16)::SIZE == 16);
    static_assert(decltype(T::reg8)::SIZE == 8);
    static_assert(!decltype(T::reg8)::SHARED);
    static_assert(decltype(T::reg32)::SHARED);
    static_assert(decltype(T::mem64)::word_size == 64);
    static_assert(decltype(T::mem64)::size == 32768);
    static_assert(decltype(T::mem32)::size == 16384);
    static_assert(decltype(T::reg16.data)::get_width() == 15);
    """))


def test_global_type_names_rdl_regfile_parameterizations(tmp_path):
    out = export(COMPILER / "global_type_names.rdl", tmp_path, top="top")
    text = read_tree(out)["top_hal.h"]
    assert_no_duplicate_classes(text)
    # rf_global vs rf_global#(.NUM(8)) are two regfile classes ...
    assert constexpr(text, "RF_GLOBAL", "NUM") == ("uint32_t", "4")
    assert constexpr(text, "RF_GLOBAL_NUM_8", "NUM") == ("uint32_t", "8")
    # ... whose local reg r_local depends on NUM: same type name, different bodies,
    # so both escalate to scoped names
    assert field(text, "RF_GLOBAL__R_LOCAL", "f_param") == (0, 3, "FieldRW")
    assert field(text, "RF_GLOBAL_NUM_8__R_LOCAL", "f_param") == (0, 7, "FieldRW")
    assert field(text, "RF_GLOBAL_NUM_8__R_LOCAL", "f_param2") == (8, 15, "FieldRW")
    # while the globally declared r_global is shared
    assert names_count(text, "R_GLOBAL") == 1
    assert "static R_GLOBAL<0x4, 13, TYPE> r2;" in text
    gxx_syntax_check(out, top_main("top_hal.h", """
    using T = TOP_HAL<0>;
    static_assert(decltype(T::rf2)::NUM == 8);
    static_assert(decltype(T::rf2.r1.f_param)::get_width() == 8);
    static_assert(decltype(T::rf1.r1.f_param)::get_width() == 4);
    """))


def names_count(text, name):
    return class_names(text).count(name)


def test_param_scope_rdl_nested_scope_escalation(tmp_path):
    out = export(COMPILER / "param_scope.rdl", tmp_path, top="param_scope")
    text = read_tree(out)["param_scope_hal.h"]
    assert_no_duplicate_classes(text)
    # reg_t is declared inside rf_t and its field width follows rf_t's N
    assert field(text, "RF_T_N_2__REG_T", "ff") == (0, 1, "FieldRW")
    assert field(text, "RF_T_N_3__REG_T", "ff") == (0, 2, "FieldRW")
    assert field(text, "RF_T__REG_T", "ff") == (0, 0, "FieldRW")
    assert constexpr(text, "RF_T_N_2", "N") == ("uint32_t", "2")
    assert constexpr(text, "RF_T", "N") == ("uint32_t", "1")
    assert "static param_scope_nm::RF_T_N_2<0x0, TYPE> rfX;" in text
    assert "static param_scope_nm::RF_T<0x8, TYPE> rfZ;" in text
    gxx_syntax_check(out, top_main("param_scope_hal.h", """
    using T = PARAM_SCOPE_HAL<0>;
    static_assert(decltype(T::rfX.rf3.rf2.rr.ff)::get_width() == 2);
    static_assert(decltype(T::rfY.rf3.rf2.rr.ff)::get_width() == 3);
    static_assert(decltype(T::rfZ.rf3.rf2.rr.ff)::get_width() == 1);
    """))


def test_nested_params_local_decl_rdl_compiles(tmp_path):
    out = export(COMPILER / "nested_params_local_decl.rdl", tmp_path, top="top")
    text = read_tree(out)["top_hal.h"]
    assert_no_duplicate_classes(text)
    # four regfile parameterizations (rf0..rf3 -> 3 distinct + default shared by rf1/rf3)
    rf_classes = [n for n in class_names(text) if re.fullmatch(r"RF(_.*)?", n)]
    assert len(rf_classes) == 3, rf_classes
    gxx_syntax_check(out, top_main("top_hal.h", """
    using T = TOP_HAL<0>;
    static_assert(T::P3 == 0x3000);
    static_assert(decltype(T::rf0)::P2 == 0x180);
    static_assert(decltype(T::rf2.at<0>())::REGFILE_PARAM == 20); // rf2 is an array
    """))


def test_per_instance_mode(tmp_path):
    out = export(COMPILER / "parameters.rdl", tmp_path, top="myAmap", per_instance=True)
    text = read_tree(out)["myamap_hal.h"]
    assert_no_duplicate_classes(text)
    # one class per instance, named after the instance
    for inst in ("REG32", "REG32_ARR", "REG16", "REG8", "MEM32", "MEM64"):
        assert names_count(text, inst) == 1, inst
    assert "static myAmap_nm::REG16<0x24, 15, TYPE> reg16;" in text
    assert field(text, "REG16", "data") == (0, 14, "FieldRW")
    gxx_syntax_check(out, top_main("myamap_hal.h"))
