# PeakRDL-halcpp

## Description

PeakRDL-halcpp is a generator for hardware abstraction layer for peripherals that enables low-level interaction with hardware.
It is based on C++ 17<br/>

### Jump straight to project [documentation](https://hep-soc.github.io/PeakRDL-halcpp/) to learn more.

#### For installation instruction click [here](https://hep-soc.github.io/PeakRDL-halcpp/docs/getting_started/installation).
#### For an instruction on how to run a simple example click [here](https://hep-soc.github.io/PeakRDL-halcpp/docs/getting_started/example)

### Parameterized components

One C++ class (and header) is generated per *parameterization* of a SystemRDL component,
named after the compiler's normalized type name (`FOO_HAL` for `foo`, `FOO_N_8_HAL` for
`foo #(.N(8))`); instances with the same parameter values share a class. Parameter values are
available as `static constexpr` members of the generated classes. `--per-instance` switches to
one class per instance. See `docs/docs/getting_started/naming.md`.

