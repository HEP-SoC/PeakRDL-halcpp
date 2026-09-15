---
sidebar_position: 4
---

# Naming of generated types

halcpp generates one C++ class per **parameterization** of a SystemRDL component. Every
class, namespace, header guard and header file name is derived from one property of the
node, `cpp_type_name`:

| SystemRDL | `cpp_type_name` | C++ |
|---|---|---|
| `addrmap foo {...}; foo a;` | `foo` | `class FOO_HAL` in `foo_hal.h`, namespace `foo_nm` |
| `addrmap foo #(longint N = 4) {...}; foo a;` | `foo` | `class FOO_HAL` in `foo_hal.h` |
| `foo #(.N(8)) b;` | `foo_N_8` | `class FOO_N_8_HAL` in `foo_n_8_hal.h`, namespace `foo_N_8_nm` |
| `reg r #(longint SIZE = 32) {...}; r #(.SIZE(16)) x;` | `r_SIZE_10` | `class R_SIZE_10` inside the addrmap namespace |
| anonymous `reg {...} ctrl;` | `ctrl` | `class CTRL` |

The name is the SystemRDL compiler's *normalized type name* (`Node.type_name`): the
definition name, extended with the values of the parameters whose value differs from the
default (integers in hexadecimal, booleans as `t`/`f`, strings as the first eight characters
of their MD5). Two instances with the same parameter values therefore share one class and one
header, instances that differ get distinct ones, and a design without parameter overrides
generates exactly the names (and files) previous versions did.

Class and header-guard names are upper-cased, file names lower-cased, namespaces keep the
case of the type name. Characters that are not valid in a C++ identifier are replaced by `_`.

## Same name, different definitions

The normalized type name is unique within one lexical scope, but two scopes may declare
local types with the same name (a `reg ctrl` inside `regfile a` and another inside
`regfile b`, or a `reg` whose field width depends on the parameter of the *enclosing*
regfile). When two definitions that would share a name render differently, halcpp renames
both to their lexically scoped name, `<scope>__<name>`, relative to the addrmap whose
namespace they live in:

```
addrmap top {
    regfile rf_a { reg ctrl { field {} en[0:0]; } ctrl; };
    regfile rf_b { reg ctrl { field {} en[3:0]; } ctrl; };
    ...
};
```

generates `top_nm::RF_A__CTRL` and `top_nm::RF_B__CTRL`. Identical definitions keep the plain
name and share one class. If the scoped names collide as well, the export fails with
`HalTypeCollisionError`; use `--per-instance` in that case.

## `--per-instance`

With `--per-instance` the key is the instance path instead of the type name: every
instance gets its own class named after its path (`top__sub__inst` for addrmaps, the path
relative to the enclosing addrmap for registers, regfiles and memories). This never
collides and does not depend on type information, so it also works for nodes coming from
importers that do not provide type names. It generates more code and the class names change
whenever an instance is renamed, so it is not the default.

## Parameter values as constexpr members

The elaborated value of every parameter of a component is exposed as a `static constexpr`
member of its class, so firmware can read it from the HAL type instead of duplicating it:

```cpp
template <uint32_t BASE, typename PARENT_TYPE>
class STM_REGS_MEM_ENTRIES_1000_MEM_WIDTH_19_HAL : public AddrmapNode<BASE, PARENT_TYPE>
{
public:
    using TYPE = STM_REGS_MEM_ENTRIES_1000_MEM_WIDTH_19_HAL<BASE, PARENT_TYPE>;

    static constexpr uint32_t MEM_ENTRIES = 4096;
    static constexpr uint32_t MEM_WIDTH = 25;
    static constexpr bool HAS_DROP = true;
    static constexpr std::string_view TAG = "stm";
    ...
};

static_assert(decltype(fpga.cap_b)::MEM_ENTRIES == 4096);
```

Integers become `uint32_t` (`uint64_t`, `int32_t` or `int64_t` when they do not fit),
booleans `bool`, strings `std::string_view` (the header then includes `<string_view>`).
Parameters of other SystemRDL types (enums, arrays, structs, references) are not emitted.
`--no-param-constexpr` disables the feature.

## Migrating from 0.4.x

Output for designs without parameter overrides is unchanged. For an instance with overrides
(`foo #(.N(8)) b;`), the header and class are now named after the parameterization
(`foo_n_8_hal.h`, `FOO_N_8_HAL`) instead of the plain type (`foo_hal.h`, `FOO_HAL`), and
each parameterization gets its own, correct layout; previously all instances silently shared
the layout of the first one. Registers nested more than one regfile deep, nested regfile
members, arrays of addrmaps and arrays of memories are now generated as well.
