from typing import TYPE_CHECKING

from peakrdl.plugins.exporter import ExporterSubcommandPlugin  # pylint: disable=import-error

from .exporter import HalExporter

if TYPE_CHECKING:
    import argparse
    from systemrdl.node import AddrmapNode


class Exporter(ExporterSubcommandPlugin):
    """PeakRDL plugin entry point for the halcpp exporter.

    Registers the ``halcpp`` subcommand with PeakRDL and wires it to
    :class:`~peakrdl_halcpp.exporter.HalExporter`.
    """

    short_desc = 'Generates C++ Hardware Abstraction Layer (HAL) libraries.'
    long_desc = 'Generates C++ Hardware Abstraction Layer (HAL) libraries.'

    def add_exporter_arguments(self, arg_group: 'argparse.ArgumentParser') -> None:
        """Registers halcpp-specific CLI arguments with the PeakRDL argument parser.

        Parameters
        ----------
        arg_group : argparse.ArgumentParser
            Argument group provided by PeakRDL into which arguments are added.
        """
        arg_group.add_argument(
            "--ext",
            nargs="*",
            help="List of addrmap modules that have implemented <name>_HAL_EXT class in \
                <name>_hal_ext.h header file, used for extending functionality."
        )

        arg_group.add_argument(
            "--list-files",
            dest="list_files",
            default=False,
            action="store_true",
            help="Dont generate files, but instead just list the files that will be \
                generated, and external files that need to be included."
        )

        arg_group.add_argument(
            "--skip-buses",
            dest="skip_buses",
            default=False,
            action="store_true",
            help="Addrmaps containing only addrmaps, not registers, can be removed by \
                passing --skip-buses flag."
        )

        arg_group.add_argument(
            "--per-instance",
            dest="per_instance",
            default=False,
            action="store_true",
            help="Generate one C++ class (and header, for addrmaps) per instance, named \
                after the instance path, instead of one per parameterization named \
                after the SystemRDL type name."
        )

        arg_group.add_argument(
            "--no-param-constexpr",
            dest="param_constexpr",
            default=True,
            action="store_false",
            help="Do not expose SystemRDL component parameters as static constexpr \
                members of the generated classes."
        )

    def do_export(self, top_node: 'AddrmapNode', options: 'argparse.Namespace') -> None:
        """Invoked by PeakRDL to run the export after argument parsing.

        Parameters
        ----------
        top_node : AddrmapNode
            Top-level addrmap node from the compiled SystemRDL input.
        options : argparse.Namespace
            Parsed CLI arguments, including ``output``, ``list_files``,
            ``ext``, ``skip_buses``, ``per_instance`` and ``param_constexpr``.
        """
        hal = HalExporter()
        hal.export(
            node=top_node,
            outdir=options.output,
            list_files=options.list_files,
            ext_modules=options.ext,
            skip_buses=options.skip_buses,
            per_instance=options.per_instance,
            param_constexpr=options.param_constexpr,
        )
