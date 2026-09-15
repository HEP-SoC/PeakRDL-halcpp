# V0.3.1

* Fix for when register has sparse fields [c3c1fcd](https://github.com/Risto97/PeakRDL-halcpp/commit/c3c1fcd57d170024843caf99a4c04fcd5e11af60)

# V0.3.0

* Refactor python code, create a class hierarchy before generating CPP files
* Copy base source files into subdirectory include/ of destination directory, generated files are still in destination directory
* Add PeakRDL option --keep-buses which will prevent omitting the addressmaps that do not contain any registers or memories but only other addressmaps, by default they are omitted.

# V0.4.0

* Header-only halcpp files documented
* Python code documented
* HalBaseNode inheriting from systemrdl Node class

# V0.4.1

* halcpp FieldBase class method field_mask() made public and new public method get_width() created

# V0.5.0

* One C++ class (and one header, for addrmaps) per *parameterization* of a SystemRDL component, keyed on the compiler's normalized type name (`myReg` vs `myReg_SIZE_10`) instead of the un-parameterized definition name. Instances that share parameter values share one class; a design with no parameter overrides generates byte-identical output to 0.4.2. Same-named local definitions that render differently are disambiguated with lexically scoped names (`rf_a__ctrl`).
* New `--per-instance` flag: one class per instance, named after the instance path.
* SystemRDL parameters are exposed as `static constexpr` members of the generated classes (`--no-param-constexpr` disables this).
* Registers nested more than one regfile deep and nested regfile members are now generated; register types shared between an addrmap and its regfiles are defined once.
* Arrays of addrmaps and arrays of memories are supported (`halcpp::AddrmapArrayNode`, `halcpp::MemArrayNode`).
* `--ext` matches instance or type names; the extension class is `<NAME>_HAL_EXT` in `<name>_hal_ext.h` as documented.
* Requires systemrdl-compiler >= 1.30.
