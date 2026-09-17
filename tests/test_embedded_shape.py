"""Embedded-shaped design: one parameterized addrmap type instantiated with several
#() overrides, plus a nested addrmap containing a parameterized child."""
import re

from conftest import (FIXTURES, export, read_tree, generated_headers, class_names,
                      assert_no_duplicate_classes, gxx_syntax_check, top_main)


def mem_size(text, member="data_mem"):
    m = re.search(r"DATA_MEM<0x[0-9a-f]+, (\d+), TYPE> %s;" % member, text)
    assert m, text
    return int(m.group(1))


def test_one_header_per_parameterization(tmp_path):
    out = export(FIXTURES / "param_addrmaps.rdl", tmp_path, top="param_top")
    tree = read_tree(out)
    top = tree["param_top_hal.h"]

    # cap_a uses values equal to the defaults -> plain name; cap_b == cap_b2 share
    expected_stm = {
        "cap_a": "stm_regs_hal.h",
        "cap_b": "stm_regs_mem_entries_1000_mem_width_19_hal.h",
        "cap_c": "stm_regs_mem_width_19_hal.h",
        "cap_d": "stm_regs_mem_entries_4000_mem_width_40_mem_words_2_hal.h",
        "cap_b2": "stm_regs_mem_entries_1000_mem_width_19_hal.h",
        "cap_e": "stm_regs_has_drop_f_tag_6c592cb2_hal.h",
    }
    stm_headers = sorted(h for h in generated_headers(out) if h.startswith("stm_regs"))
    # + the parameterization instantiated inside composite#(.E(1024))
    assert stm_headers == sorted(set(expected_stm.values()) | {"stm_regs_mem_entries_400_mem_width_19_hal.h"})

    # every #include names a file that was written, and every member's class comes
    # from the expected header
    for inc in re.findall(r'#include "([^"]+_hal\.h)"', top):
        assert inc in tree, inc
    for inst, header in expected_stm.items():
        cls = header[:-2].upper()
        assert re.search(r"static %s<0x[0-9a-f]+, TYPE> %s;" % (cls, inst), top), (inst, cls)

    # per-instance mem SIZE = MEM_ENTRIES * MEM_WORDS * 4 bytes
    sizes = {inst: mem_size(tree[h]) for inst, h in expected_stm.items()}
    assert sizes == {"cap_a": 0x20000, "cap_b": 0x4000, "cap_c": 0x20000, "cap_d": 0x20000,
                     "cap_b2": 0x4000, "cap_e": 0x20000}
    # array-dimension and field-width dependent child (ctrl_regs)
    assert "FieldRW<0, 3, TYPE> en;" in tree["ctrl_regs_hal.h"]
    assert "FieldRW<0, 7, TYPE> en;" in tree["ctrl_regs_n_8_hal.h"]
    assert "RegArrayNode<ctrl_regs_N_8_nm::ST, 0x10, 32, 4, TYPE , 8> st;" in tree["ctrl_regs_n_8_hal.h"]
    # ispresent driven by a boolean parameter
    assert "dropped_bytes" in tree["stm_regs_hal.h"]
    assert "dropped_bytes" not in tree["stm_regs_has_drop_f_tag_6c592cb2_hal.h"]
    # nested parameterized addrmap
    assert '#include "stm_regs_mem_entries_400_mem_width_19_hal.h"' in tree["composite_e_400_hal.h"]
    assert mem_size(tree["stm_regs_mem_entries_400_mem_width_19_hal.h"]) == 0x1000
    assert '#include "stm_regs_mem_entries_1000_mem_width_19_hal.h"' in tree["composite_hal.h"]

    for name, text in tree.items():
        assert_no_duplicate_classes(text, name)

    # constexpr parameter members, checked by the C++ compiler
    assert "#include <string_view>" in tree["stm_regs_hal.h"]
    gxx_syntax_check(out, top_main("param_top_hal.h", """
    using T = PARAM_TOP_HAL<0x40000000>;
    static_assert(decltype(T::cap_a)::MEM_ENTRIES == 32768);
    static_assert(decltype(T::cap_b)::MEM_ENTRIES == 4096);
    static_assert(decltype(T::cap_b)::MEM_WIDTH == 25);
    static_assert(decltype(T::cap_d)::MEM_WORDS == 2);
    static_assert(decltype(T::cap_e)::HAS_DROP == false);
    static_assert(decltype(T::cap_e)::TAG == std::string_view("nodrop"));
    static_assert(decltype(T::cap_a)::TAG == std::string_view("stm"));
    static_assert(std::is_same_v<decltype(T::cap_b), decltype(T::cap_b2)> == false); // different BASE
    static_assert(decltype(T::cap_b.data_mem)::size == 0x4000);
    static_assert(decltype(T::cap_d.data_mem)::size == 0x20000);
    static_assert(decltype(T::ctrl8)::N == 8);
    static_assert(decltype(T::ctrl8.ctrl.en)::get_width() == 8);
    static_assert(decltype(T::ctrl4.ctrl.en)::get_width() == 4);
    static_assert(decltype(T::comp_small)::E == 1024);
    static_assert(decltype(T::comp_small.cap.data_mem)::size == 0x1000);
    static_assert(T::cap_b.data_mem.get_abs_addr() == 0x40000000 + 0x80000 + 0x4000);
    """))


def test_no_param_constexpr(tmp_path):
    out = export(FIXTURES / "param_addrmaps.rdl", tmp_path, top="param_top", param_constexpr=False)
    for name, text in read_tree(out).items():
        assert "static constexpr" not in text, name
        assert "<string_view>" not in text, name
    gxx_syntax_check(out, top_main("param_top_hal.h"))


def test_per_instance(tmp_path):
    out = export(FIXTURES / "param_addrmaps.rdl", tmp_path, top="param_top", per_instance=True)
    headers = generated_headers(out)
    # one header per addrmap instance path
    assert "param_top__cap_b_hal.h" in headers
    assert "param_top__cap_b2_hal.h" in headers
    assert "param_top__comp_small__cap_hal.h" in headers
    tree = read_tree(out)
    assert mem_size(tree["param_top__cap_b2_hal.h"]) == 0x4000
    assert mem_size(tree["param_top__cap_d_hal.h"]) == 0x20000
    gxx_syntax_check(out, top_main("param_top_hal.h", """
    using T = PARAM_TOP_HAL<0>;
    static_assert(decltype(T::cap_d.data_mem)::size == 0x20000);
    """))
