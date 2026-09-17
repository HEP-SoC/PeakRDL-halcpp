from typing import TYPE_CHECKING, Optional, Iterator, List, Tuple, Any, Dict
import itertools
import logging
import re

from systemrdl.node import Node, RootNode, AddrmapNode, MemNode, RegfileNode
from systemrdl.node import RegNode, FieldNode, SignalNode, AddressableNode


if TYPE_CHECKING:
    from systemrdl.compiler import RDLEnvironment
    from .typeregistry import TypeRegistry

# Logger generation for halnode module
halnode_logger = logging.getLogger("halnode_logger")
# Console handler
ch = logging.StreamHandler()
# create formatter and add it to the handlers
formatter = logging.Formatter('%(name)s - %(levelname)s: %(message)s')
ch.setFormatter(formatter)
# add the handlers to the logger
halnode_logger.addHandler(ch)

_NON_IDENTIFIER_CHARS = re.compile(r'[^A-Za-z0-9_]')


def sanitize_identifier(name: str) -> str:
    """Turns an arbitrary string into a valid C++ identifier.

    Characters outside ``[A-Za-z0-9_]`` become ``_`` and a leading digit is
    prefixed with ``_``. Names produced by the SystemRDL compiler's type name
    normalization are already valid identifiers, so this only matters for nodes
    coming from non-RDL importers or for ``--per-instance`` paths.
    """
    name = _NON_IDENTIFIER_CHARS.sub('_', name)
    if not name or name[0].isdigit():
        name = '_' + name
    return name


def cpp_string_literal(value: str) -> str:
    """Returns ``value`` as a double-quoted C++ string literal."""
    out = []
    for ch in value:
        if ch == '\\':
            out.append('\\\\')
        elif ch == '"':
            out.append('\\"')
        elif ch == '\n':
            out.append('\\n')
        elif ch == '\t':
            out.append('\\t')
        elif ord(ch) < 0x20 or ord(ch) == 0x7f:
            out.append('\\x%02x' % ord(ch))
        else:
            out.append(ch)
    return '"' + ''.join(out) + '"'


class HalBaseNode(Node):
    """HAL node base class.

    This class inherits from the systemrdl Node class. Each subclass will also inherit
    its systemrdl Node subclass specialization counterpart (e.g, HalFieldNode inherits
    from FieldNode).

    .. inheritance-diagram:: peakrdl_halcpp.halnode.HalAddrmapNode
                             peakrdl_halcpp.halnode.HalRegNode
                             peakrdl_halcpp.halnode.HalMemNode
                             peakrdl_halcpp.halnode.HalRegfileNode
                             peakrdl_halcpp.halnode.HalFieldNode
        :top-classes: HalBaseNode
        :parts: 1

    Class methods:

        - :func:`get_docstring`
        - :func:`_halfactory`
        - :func:`halunrolled`
        - :func:`halchildren`
        - :func:`haldescendants`
    """

    #: Type registry that decides the C++ name of every node. Set by
    #: :class:`~peakrdl_halcpp.exporter.HalExporter` for the duration of an export.
    #: When ``None`` (e.g., nodes used outside of an export), :attr:`cpp_type_name`
    #: falls back to :attr:`base_type_key`.
    _names: Optional['TypeRegistry'] = None

    #: Cache of :func:`signature` results, keyed by instance path. Reset per export.
    _signature_cache: Dict[str, tuple] = {}

    def __iter__(self):
        # Make this class iterable
        yield self

    @property
    def inst_name_hal(self) -> str:
        """Return the node name with the '_hal' suffix."""
        return super().inst_name.lower() + "_hal"

    @property
    def orig_type_name_hal(self) -> str:
        """Return the original type name with the '_hal' suffix."""
        return super().orig_type_name.lower() + "_hal"

    @property
    def orig_type_name(self) -> str:
        """Returns type_name if orig_type_name is none.

        Node instantiate anonymously do not have orig_type_name so use type_name.
        Only used for ``--ext`` matching and messages; C++ names come from
        :attr:`cpp_type_name`.
        """
        if super().orig_type_name is not None:
            return super().orig_type_name
        else:
            return super().type_name

    # ------------------------------------------------------------------
    # C++ type naming (one class per parameterization)
    # ------------------------------------------------------------------

    @property
    def owner_addrmap(self) -> Optional['HalAddrmapNode']:
        """Returns the nearest ancestor addrmap, i.e., the addrmap whose C++
        namespace holds this node's class. ``None`` for a top-level addrmap.
        """
        parent = self.parent
        while parent is not None and not isinstance(parent, RootNode):
            if isinstance(parent, AddrmapNode):
                return HalAddrmapNode(parent)
            parent = parent.parent
        return None

    @property
    def path_key(self) -> str:
        """Instance path without array indices, used as a stable identity for caches."""
        return self.get_path(array_suffix="", empty_array_suffix="")

    @property
    def base_type_key(self) -> str:
        """The default C++ type key: the compiler's *normalized* type name.

        ``type_name`` is normalized per parameterization by the SystemRDL compiler
        (e.g., ``myReg_SIZE_10`` for ``myReg #(.SIZE(16))``), so instances with
        different parameter values get different keys while instances that only use
        the defaults keep the plain definition name. Falls back to
        ``orig_type_name`` and finally to the instance path for imported nodes
        without type information.
        """
        name = super().type_name
        if name is None:
            name = super().orig_type_name
        if name is None:
            name = self.path_key.replace('.', '__')
        return sanitize_identifier(name)

    @property
    def scoped_type_key(self) -> str:
        """Lexically scoped type key used to disambiguate colliding definitions.

        Built from ``get_global_type_name("__")``. For nodes living in an addrmap
        namespace (regs, regfiles, mems) the owning addrmap's own scope prefix is
        removed, since the namespace already provides it. Falls back to
        :attr:`base_type_key` when scope information is unavailable.
        """
        name = self.get_global_type_name("__")
        if name is None:
            return self.base_type_key
        owner = self.owner_addrmap
        if owner is not None:
            owner_name = owner.get_global_type_name("__")
            if owner_name is not None and name.startswith(owner_name + "__"):
                name = name[len(owner_name) + 2:]
        return sanitize_identifier(name)

    @property
    def instance_key(self) -> str:
        """Per-instance key (``--per-instance``): the instance path with array
        indices dropped and ``.`` replaced by ``__``. For nodes living in an addrmap
        namespace (regs, regfiles, mems) the path is relative to the owning addrmap;
        addrmaps use the full path since their classes are global.
        """
        path = self.path_key
        owner = self.owner_addrmap
        if owner is not None and not isinstance(self, AddrmapNode):
            owner_path = owner.path_key
            if path.startswith(owner_path + "."):
                path = path[len(owner_path) + 1:]
        return sanitize_identifier(path.replace('.', '__'))

    @property
    def cpp_type_name(self) -> str:
        """The name this node's type is rendered with in C++ (class, namespace,
        header guard and file name are all derived from it).

        Resolved by the :class:`~peakrdl_halcpp.typeregistry.TypeRegistry` of the
        running export, which keys on :attr:`base_type_key` (or
        :attr:`instance_key`) and escalates to :attr:`scoped_type_key` on
        collisions.
        """
        if HalBaseNode._names is not None:
            return HalBaseNode._names.resolve(self)
        return self.base_type_key

    @property
    def cpp_type_name_hal(self) -> str:
        """Return :attr:`cpp_type_name` lower-cased with the '_hal' suffix."""
        return self.cpp_type_name.lower() + "_hal"

    @property
    def cpp_parameters(self) -> List[Tuple[str, str, str]]:
        """Returns the component's parameters as ``(name, cpp_type, literal)`` tuples
        suitable for ``static constexpr`` members.

        Integers map to ``uint32_t`` when they fit, otherwise ``uint64_t``
        (``int32_t``/``int64_t`` when negative); booleans to ``bool``; strings to
        ``std::string_view``. Parameters of other RDL types (enums, arrays,
        structs, references) are skipped.
        """
        result = []
        for name, value in self.parameters.items():
            if isinstance(value, bool):
                result.append((name, "bool", "true" if value else "false"))
            elif isinstance(value, int):
                if 0 <= value <= 0xFFFFFFFF:
                    result.append((name, "uint32_t", str(value)))
                elif value > 0xFFFFFFFF:
                    result.append((name, "uint64_t", f"{value}ULL"))
                elif value >= -0x80000000:
                    result.append((name, "int32_t", str(value)))
                else:
                    result.append((name, "int64_t", f"{value}LL"))
            elif isinstance(value, str):
                result.append((name, "std::string_view", cpp_string_literal(value)))
        return result

    @property
    def has_string_parameter(self) -> bool:
        """True if any constexpr parameter member needs ``<string_view>``."""
        return any(t == "std::string_view" for _, t, _ in self.cpp_parameters)

    def signature(self) -> tuple:
        """Returns a hashable, name-independent description of everything the C++
        class generated for this node depends on.

        Two nodes with equal signatures render identical class bodies (given the
        same class name) and may share one class; two nodes with the same type key
        but different signatures must not. Results are cached per instance path
        for the duration of an export.
        """
        key = type(self).__name__ + ":" + self.path_key
        sig = HalBaseNode._signature_cache.get(key)
        if sig is None:
            sig = self._signature()
            HalBaseNode._signature_cache[key] = sig
        return sig

    def _signature(self) -> tuple:
        return (tuple(self.cpp_parameters),)

    def _child_decl_signature(self, child: 'HalBaseNode') -> tuple:
        """Signature of one member declaration line of a class (regfile or addrmap)."""
        sig: Tuple[Any, ...] = (child.inst_name, type(child).__name__, child.address_offset)
        if child.is_array:  # pylint: disable=no-member
            sig += (child.array_stride, tuple(child.array_dimensions))  # pylint: disable=no-member
        else:
            sig += (None, None)
        if isinstance(child, HalRegNode):
            sig += (child.width,)
        elif isinstance(child, HalMemNode):
            sig += (child.size,)
        elif isinstance(child, HalAddrmapNode):
            sig += (child.is_bus,)
        return sig + (child.signature(),)

    @property
    def is_bus(self) -> bool:
        """Returns True if the HAL node is considered a bus (i.e., an addrmap containing only addrmaps).

        Always returns False for non-addrmap nodes. Overridden in :class:`HalAddrmapNode`.
        """
        return False

    def get_docstring(self) -> str:
        """Converts the node description property into a C++ multi-line comment.

        Returns
        -------
        str
            A ``/* ... */`` formatted comment containing the node's ``desc`` property,
            or an empty string if no description is set.
        """
        desc = "/*\n"
        if self.get_property('desc') is not None:
            for l in self.get_property('desc').splitlines():
                desc = desc + " * " + l + "\n"
            return desc + " */"
        return ""

    @staticmethod
    def _halfactory(inst: Node, env: 'RDLEnvironment', parent: Optional['Node'] = None) -> Optional['Node']:
        """Factory method that wraps a systemrdl Node in its corresponding HAL subclass.

        Adapted from the systemrdl Node factory. Returns ``None`` for unsupported
        node types (e.g., :class:`~systemrdl.node.SignalNode`).

        Parameters
        ----------
        inst : Node
            The systemrdl node instance to wrap.
        env : RDLEnvironment
            The systemrdl compilation environment.
        parent : Node, optional
            The parent node.

        Returns
        -------
        Node or None
            The wrapped HAL node, or ``None`` if the node type is not supported.
        """
        if isinstance(inst, FieldNode):
            return HalFieldNode(inst)
        elif isinstance(inst, RegNode):
            return HalRegNode(inst)
        elif isinstance(inst, RegfileNode):
            return HalRegfileNode(inst)
        elif isinstance(inst, AddrmapNode):
            return HalAddrmapNode(inst)
        elif isinstance(inst, MemNode):
            return HalMemNode(inst)
        elif isinstance(inst, SignalNode):
            # Signals are not supported by this plugin
            return None
        else:
            halnode_logger.error(f'inst type {type(inst)} is not recognized')
            raise RuntimeError

    def halunrolled(self) -> Iterator['Node']:
        """Yields one HAL node per array element, or yields the node itself if not an array.

        Adapted from the systemrdl Node unrolling logic. For array nodes, each yielded
        node has its ``current_idx`` set to the corresponding index tuple.
        """
        cls = type(self)
        if isinstance(self, AddressableNode) and self.is_array:  # pylint: disable=no-member
            # Is an array. Yield a Node object for each instance
            range_list = [
                range(n) for n in self.array_dimensions]  # pylint: disable=no-member
            for idxs in itertools.product(*range_list):
                N = cls(self)
                N.current_idx = idxs  # type: ignore
                yield N
        else:
            # Not an array. Nothing to unroll
            yield cls(self.inst, self.env, self.parent)

    def halchildren(self,
                    children_type: 'Node' = Node,
                    unroll: bool = False,
                    skip_not_present: bool = True,
                    skip_buses: bool = False,
                    bus_offset: int = 0
                    ) -> Iterator['Node']:
        """Yields HAL-wrapped children of this node, with optional filtering.

        Wraps systemrdl ``Node.children`` so that each child is converted to the
        appropriate HAL subclass via :func:`_halfactory`.

        Parameters
        ----------
        children_type : Node, optional
            Only yield children that are instances of this type. Defaults to :class:`~systemrdl.node.Node`
            (all types).
        unroll : bool, optional
            If True, unroll array children into individual element nodes.
        skip_not_present : bool, optional
            If True (default), skip nodes whose ``ispresent`` property is False.
        skip_buses : bool, optional
            If True, transparent bus addrmaps (containing only addrmaps) are
            flattened and their children are yielded instead.
        bus_offset : int, optional
            Cumulative address offset inherited from skipped bus nodes.

        Deduplication of types is not done here; the
        :class:`~peakrdl_halcpp.typeregistry.TypeRegistry` decides which node
        renders each C++ class.
        """

        for child in self.children(unroll, skip_not_present):
            halchild = HalBaseNode._halfactory(child, self.env, self)
            if isinstance(halchild, children_type):
                if skip_buses and halchild.is_bus:
                    child_bus_offset = bus_offset + halchild.address_offset
                    yield from halchild.halchildren(children_type, unroll, skip_not_present, skip_buses, child_bus_offset)
                else:
                    halchild.bus_offset = bus_offset
                    yield halchild

    def haldescendants(self,
                       descendants_type: 'Node' = Node,
                       unroll: bool = False,
                       skip_not_present: bool = True,
                       in_post_order: bool = False,
                       skip_buses: bool = False,
                       bus_offset: int = 0
                       ) -> Iterator['Node']:
        """Yields all HAL-wrapped descendants of this node, with optional filtering.

        Adapted from systemrdl ``Node.descendants``. Recursively calls
        :func:`halchildren` to traverse the full subtree.

        Parameters
        ----------
        descendants_type : Node, optional
            Only yield descendants that are instances of this type. Defaults to
            :class:`~systemrdl.node.Node` (all types).
        unroll : bool, optional
            If True, unroll array nodes into individual element nodes.
        skip_not_present : bool, optional
            If True (default), skip nodes whose ``ispresent`` property is False.
        in_post_order : bool, optional
            If True, yield children before their parent (post-order traversal).
            Defaults to pre-order.
        skip_buses : bool, optional
            If True, transparent bus addrmaps are flattened and their children
            are yielded instead.
        bus_offset : int, optional
            Cumulative address offset inherited from skipped bus nodes.
        """

        for child in self.halchildren(descendants_type, unroll, skip_not_present, skip_buses, bus_offset):
            if isinstance(child, descendants_type):
                child_bus_offset = 0
                if skip_buses and self.is_bus:
                    child_bus_offset = bus_offset + child.address_offset

                if in_post_order:
                    yield from child.haldescendants(descendants_type, unroll, skip_not_present, in_post_order, skip_buses, child_bus_offset)

                if not (skip_buses and child.is_bus):
                    yield child

                if not in_post_order:
                    yield from child.haldescendants(descendants_type, unroll, skip_not_present, in_post_order, skip_buses, child_bus_offset)


class HalFieldNode(HalBaseNode, FieldNode):
    """HalFieldNode class inheriting from HalBaseNode class and systemrdl FieldNode class.

        Class methods:

        - :func:`get_enums`
    """

    def __init__(self, node: FieldNode):
        # Use the system-RDL AddrmapNode class initialization
        super().__init__(node.inst, node.env, node.parent)

    @property
    def address_offset(self) -> int:
        """Always returns 0. Fields have no independent address; the offset is on the parent register."""
        return 0

    @property
    def cpp_access_type(self) -> str:
        """C++ access right template selection."""
        if self.is_sw_readable and self.is_sw_writable:
            return "FieldRW"
        elif self.is_sw_writable and not self.is_sw_readable:
            return "FieldWO"
        elif self.is_sw_readable:
            return "FieldRO"
        else:
            raise ValueError(f'Node field access rights are not found \
                              {self.inst.inst_name}')

    def get_enums(self):
        """Returns the enumeration(s) of a FieldNode.

        Inside an addrmap node, all enumerations must have a different name.
        The jinja template used to create the C++ header filters enumerations
        with already-existing names.

        Returns
        -------
        tuple
            ``(has_enum, enum_cls_name, enum_strings, enum_values, enum_desc, const_width)``
            where ``has_enum`` is a bool indicating whether an encoding is defined.
            All other elements are ``None`` when ``has_enum`` is False.
        """
        encode = self.get_property('encode')
        if encode is not None:
            enum_cls_name = encode.type_name
            enum_strings = []
            enum_values = []
            enum_desc = []
            for k in encode.members:
                enum_strings.append(encode.members[k].name)
                enum_values.append(encode.members[k].value)
                enum_desc.append(encode.members[k].rdl_desc)

            const_width = max(enum_values).bit_length()

            return True, enum_cls_name, enum_strings, enum_values, enum_desc, const_width

        return False, None, None, None, None, None

    def _signature(self) -> tuple:
        has_enum, enum_name, enum_strings, enum_values, enum_desc, const_width = self.get_enums()
        enum_sig = None
        if has_enum:
            enum_sig = (enum_name, tuple(enum_strings), tuple(enum_values), tuple(enum_desc), const_width)
        return (self.inst_name, self.low, self.high, self.cpp_access_type, enum_sig)


class HalRegNode(HalBaseNode, RegNode):
    """HAL node wrapping a SystemRDL register (:class:`~systemrdl.node.RegNode`).

    Inherits from :class:`HalBaseNode` and :class:`~systemrdl.node.RegNode`.

    Class methods:

    - :func:`get_template_line`
    - :func:`get_cls_tmpl_params`
    """

    def __init__(self, node: RegNode):
        # Use the system-RDL AddrmapNode class initialization
        super().__init__(node.inst, node.env, node.parent)

        self.bus_offset = 0

    @property
    def cpp_access_type(self):
        """C++ access right template selection."""
        if self.has_sw_readable and self.has_sw_writable:
            return "RegRW"
        elif self.has_sw_writable and not self.has_sw_readable:
            return "RegWO"
        elif self.has_sw_readable:
            return "RegRO"
        assert False

    @property
    def address_offset(self) -> int:
        """Returns the address offset adjusted by the accumulated bus offset.

        For array registers with no current index set, the offset of the first
        element is used.
        """
        if self.is_array and self.current_idx is None:
            return self.bus_offset + next(self.halunrolled()).address_offset
        else:
            return self.bus_offset + super().address_offset

    @property
    def width(self) -> int:
        """Returns the register width in bits, derived from the highest bit position of its fields."""
        return max([c.high for c in self.halchildren(HalFieldNode)]) + 1

    def _signature(self) -> tuple:
        fields = tuple(f.signature() for f in self.halchildren(HalFieldNode))
        return (self.get_docstring(), self.cpp_access_type, self.has_sw_writable,
                fields, tuple(self.cpp_parameters))

    def get_template_line(self) -> str:
        """Returns the class template string."""
        return f"template <uint32_t BASE, uint32_t WIDTH, typename PARENT_TYPE>"

    def get_cls_tmpl_params(self) -> str:
        """Returns the class template parameter string.

        These parameters must match the the template returned by :func:`get_template_line`.
        """
        return "<BASE, WIDTH, PARENT_TYPE>"


class HalRegfileNode(HalBaseNode, RegfileNode):
    """HAL node wrapping a SystemRDL register file (:class:`~systemrdl.node.RegfileNode`).

    Inherits from :class:`HalBaseNode` and :class:`~systemrdl.node.RegfileNode`.

    Class methods:

    - :func:`get_template_line`
    - :func:`get_cls_tmpl_params`
    """

    def __init__(self, node: RegfileNode):
        # Use the system-RDL AddrmapNode class initialization
        super().__init__(node.inst, node.env, node.parent)

        self.bus_offset = 0

    @property
    def cpp_access_type(self):
        """C++ access right template selection.

        For RegfileNodes, the access rights are selected at lower
        levels (e.g., registers).
        """
        return "RegfileNode"

    @property
    def address_offset(self) -> int:
        """Returns the address offset adjusted by the accumulated bus offset.

        For array register files with no current index set, the offset of the
        first element is used.
        """
        if self.is_array and self.current_idx is None:
            return self.bus_offset + next(self.halunrolled()).address_offset
        else:
            return self.bus_offset + super().address_offset

    def _signature(self) -> tuple:
        members = tuple(self._child_decl_signature(c)
                        for c in self.halchildren((HalRegNode, HalRegfileNode)))
        return (self.get_docstring(), members, tuple(self.cpp_parameters))

    def get_template_line(self) -> str:
        """Returns the class template string."""
        return f"template <uint32_t BASE, typename PARENT_TYPE>"

    def get_cls_tmpl_params(self) -> str:
        """Returns the class template parameter string.

        These parameters must match the the template returned by :func:`get_template_line`.
        """
        return "<BASE, PARENT_TYPE>"


class HalMemNode(HalBaseNode, MemNode):
    """HAL node wrapping a SystemRDL memory (:class:`~systemrdl.node.MemNode`).

    Inherits from :class:`HalBaseNode` and :class:`~systemrdl.node.MemNode`.

    Class methods:

    - :func:`get_template_line`
    - :func:`get_cls_tmpl_params`
    """

    def __init__(self, node: MemNode):
        # Use the system-RDL MemNode class initialization
        super().__init__(node.inst, node.env, node.parent)

        self.bus_offset = 0

    @property
    def address_offset(self) -> int:
        """Returns the address offset adjusted by the accumulated bus offset.

        For memory arrays with no current index set, the offset of the first
        element is used.
        """
        if self.is_array and self.current_idx is None:
            return self.bus_offset + next(self.halunrolled()).address_offset
        else:
            return self.bus_offset + super().address_offset

    def get_template_line(self) -> str:
        """Returns the class template string."""
        return f"template <uint32_t BASE, uint32_t SIZE, typename PARENT_TYPE>"

    def get_cls_tmpl_params(self) -> str:
        """Returns the class template parameter string.

        These parameters must match the the template returned by :func:`get_template_line`.
        """
        return "<BASE, SIZE, PARENT_TYPE>"


class HalAddrmapNode(HalBaseNode, AddrmapNode):
    """HAL node wrapping a SystemRDL address map (:class:`~systemrdl.node.AddrmapNode`).

    Inherits from :class:`HalBaseNode` and :class:`~systemrdl.node.AddrmapNode`.

    Class methods:

    - :func:`get_template_line`
    - :func:`get_cls_tmpl_params`
    """

    #: Whether transparent buses are flattened in the running export (set by the registry)
    _skip_buses: bool = False

    def __init__(self, node: AddrmapNode):
        # Use the system-RDL AddrmapNode class initialization
        super().__init__(node.inst, node.env, node.parent)
        #: The bus offset is used for address offset correction when the --skip-buses option is used
        self.bus_offset = 0

    @property
    def is_top_node(self) -> bool:
        """Checks if this is the top node."""
        return isinstance(self.parent, RootNode)

    @property
    def address_offset(self) -> int:
        """Returns the address offset adjusted by the accumulated bus offset.

        For addrmap arrays with no current index set, the offset of the first
        element is used.
        """
        if self.is_array and self.current_idx is None:
            return self.bus_offset + next(self.halunrolled()).address_offset
        else:
            return self.bus_offset + super().address_offset

    def _signature(self) -> tuple:
        # skip_buses is a property of the export, not the node: the registry sets
        # it on the class so that signatures reflect the flattened hierarchy.
        members = tuple(self._child_decl_signature(c)
                        for c in self.halchildren(skip_buses=HalAddrmapNode._skip_buses))
        return (self.get_docstring(), self.is_top_node, self.is_bus, members,
                tuple(self.cpp_parameters))

    @property
    def is_bus(self) -> bool:
        """Returns True if this addrmap contains only other addrmaps (i.e., is a transparent bus)."""
        for child in self.halchildren():
            if not isinstance(child, HalAddrmapNode):
                return False
        return True

    @property
    def is_mem_addrmap(self) -> bool:
        """Returns True if this addrmap contains only :class:`HalMemNode` children."""
        for child in self.halchildren():
            if not isinstance(child, HalMemNode):
                return False
        return True

    def get_template_line(self) -> str:
        """Returns the class template string."""
        if self.is_top_node:
            # Parent is set to void by default for the top node
            return "template <uint32_t BASE, typename PARENT_TYPE=void>"
        return "template <uint32_t BASE, typename PARENT_TYPE>"

    def get_cls_tmpl_params(self) -> str:
        """Returns the class template parameter string.

        These parameters must match the the template returned by :func:`get_template_line`.
        """
        return "<BASE, PARENT_TYPE>"
