"""Global registry deciding which C++ class each SystemRDL node renders as.

halcpp emits one C++ class per *parameterization* of a SystemRDL component: the
key is the compiler's normalized ``type_name`` (``myReg`` vs ``myReg_SIZE_10``),
so instances that share parameter values share one class while instances with
different values get distinct classes. Optionally (``--per-instance``) the key is
the instance path instead.

Because the normalized type name is not unique across lexical scopes (two
regfiles may each declare a local ``reg ctrl``), the registry compares a
name-independent :func:`~peakrdl_halcpp.halnode.HalBaseNode.signature` of every
node sharing a key. Nodes with equal signatures share the class; if the
signatures differ, the colliding definitions are renamed to their lexically
scoped type name (``rf_a__ctrl``). A collision that survives that escalation is
an error.
"""
from collections import OrderedDict
from itertools import chain
from typing import Dict, List, Tuple, Optional, Any

from .halnode import (HalBaseNode, HalAddrmapNode, HalRegNode, HalRegfileNode,
                      HalMemNode, halnode_logger)


class HalTypeCollisionError(RuntimeError):
    """Raised when two different definitions would render the same C++ class.

    Use ``--per-instance`` to work around it.
    """


class AddrmapEntry:
    """Everything the header template needs for one addrmap class.

    Attributes
    ----------
    node : HalAddrmapNode
        Representative instance of the addrmap type (the first one encountered).
    direct_regs : List[HalRegNode]
        Register types instantiated directly in the addrmap, one per C++ name.
    regfile_regs : List[HalRegNode]
        Register types instantiated in the addrmap's regfiles (any depth,
        regfiles in pre-order) that are not already in ``direct_regs``.
    regfiles : List[HalRegfileNode]
        Regfile types to define, post-order (nested regfiles before their parents),
        one per C++ name.
    mems : List[HalMemNode]
        Memory types to define, one per C++ name.
    child_addrmaps : List[HalAddrmapNode]
        Child addrmap types to ``#include``, one per C++ name.
    """

    def __init__(self, node: HalAddrmapNode):
        self.node = node
        self.direct_regs: List[HalRegNode] = []
        self.regfile_regs: List[HalRegNode] = []
        self.regfiles: List[HalRegfileNode] = []
        self.mems: List[HalMemNode] = []
        self.child_addrmaps: List[HalAddrmapNode] = []

    @property
    def regs(self) -> List[HalRegNode]:
        """All register types to define in the addrmap namespace, in emission order."""
        return self.direct_regs + self.regfile_regs

    @property
    def reg_groups(self) -> List[List[HalRegNode]]:
        """``[direct_regs, regfile_regs]``: the two groups 0.4.2 rendered as separate
        sections (kept so that output stays byte-identical)."""
        return [self.direct_regs, self.regfile_regs]

    @property
    def cpp_type_name(self) -> str:
        return self.node.cpp_type_name

    @property
    def cpp_type_name_hal(self) -> str:
        return self.node.cpp_type_name_hal

    @property
    def has_string_parameter(self) -> bool:
        """True if any class in this header needs ``<string_view>``."""
        return any(n.has_string_parameter
                   for n in chain([self.node], self.direct_regs, self.regfile_regs,
                                  self.regfiles, self.mems))


#: (scope, key, signature) identifying one C++ class
Identity = Tuple[Any, ...]


class TypeRegistry:
    """Collects every addressable node of a design and resolves its C++ name.

    Constructing the registry walks the whole hierarchy below ``top`` (transparent
    buses flattened when ``skip_buses`` is set), resolves all names and installs
    itself as :attr:`HalBaseNode._names` so that ``node.cpp_type_name`` works for
    any node wrapped afterwards.

    Parameters
    ----------
    top : HalAddrmapNode
        Top-level addrmap of the export.
    skip_buses : bool
        Flatten addrmaps that contain only addrmaps.
    per_instance : bool
        Key classes on the instance path instead of the normalized type name.
    """

    def __init__(self, top: HalAddrmapNode, skip_buses: bool = False, per_instance: bool = False):
        self.top = top
        self.skip_buses = skip_buses
        self.per_instance = per_instance

        HalBaseNode._names = None
        HalBaseNode._signature_cache.clear()
        HalAddrmapNode._skip_buses = skip_buses

        # (scope, key) -> {signature -> [nodes]}
        self._groups: Dict[Tuple[Any, str], 'OrderedDict[tuple, List[Any]]'] = OrderedDict()
        # full identity -> resolved C++ type name
        self._names: Dict[Identity, str] = {}
        # addrmap identity -> entry, in header emission order
        self._entries: 'OrderedDict[Identity, AddrmapEntry]' = OrderedDict()

        self._collect()
        self._resolve()
        HalBaseNode._names = self
        self._fill_entries()

    # ------------------------------------------------------------------
    # keys
    # ------------------------------------------------------------------

    def _key(self, node: HalBaseNode) -> str:
        return node.instance_key if self.per_instance else node.base_type_key

    def _sig(self, node: HalBaseNode) -> tuple:
        # In per-instance mode every instance is its own class; the signature only
        # has to be stable, not discriminating.
        return () if self.per_instance else node.signature()

    def _identity(self, node: HalBaseNode) -> Identity:
        """Identity of the class ``node`` belongs to: (scope, key, signature)."""
        return (self._scope(node), self._key(node), self._sig(node))

    def _scope(self, node: HalBaseNode) -> Optional[Identity]:
        """The C++ scope a class lives in: ``None`` (global) for addrmaps, otherwise
        the identity of the owning addrmap's class (its namespace)."""
        if isinstance(node, HalAddrmapNode):
            return None
        owner = node.owner_addrmap
        if owner is None:
            return None
        return self._identity(owner)

    # ------------------------------------------------------------------
    # collection and resolution
    # ------------------------------------------------------------------

    def _collect(self) -> None:
        top: Any = self.top
        descendants = top.haldescendants(
            (HalAddrmapNode, HalRegNode, HalRegfileNode, HalMemNode),
            skip_buses=self.skip_buses)
        node: Any
        for node in chain(descendants, [self.top]):
            scope, key, sig = self._identity(node)
            group = self._groups.setdefault((scope, key), OrderedDict())
            group.setdefault(sig, []).append(node)
            if isinstance(node, HalAddrmapNode):
                self._entries.setdefault((scope, key, sig), AddrmapEntry(node))

    def _resolve(self) -> None:
        # scope -> {final name -> identity}, to detect any remaining clash
        taken: Dict[Any, Dict[str, Identity]] = {}
        escalations = []
        for (scope, key), sig_groups in self._groups.items():
            if len(sig_groups) == 1:
                candidates = {next(iter(sig_groups)): key}
            else:
                # Same key, different renderings: escalate to lexically scoped names
                candidates = {sig: nodes[0].scoped_type_key for sig, nodes in sig_groups.items()}
                escalations.append((key, sig_groups))
            for sig, name in candidates.items():
                identity = (scope, key, sig)
                self._names[identity] = name
                scope_taken = taken.setdefault(scope, {})
                if name in scope_taken and scope_taken[name] != identity:
                    self._raise_collision(name, sig_groups[sig], self._nodes_of(scope_taken[name]))
                scope_taken[name] = identity

        for key, sig_groups in escalations:
            names = ", ".join(sorted({self._names[(self._scope(n[0]), key, s)]
                                       for s, n in sig_groups.items()}))
            halnode_logger.info(f"Type name '{key}' is shared by {len(sig_groups)} different "
                                f"definitions; using scoped names: {names}")

        # Header file names are lower-cased: make sure they stay distinct
        files: Dict[str, Identity] = {}
        for identity, entry in self._entries.items():
            fname = self._names[identity].lower()
            if fname in files:
                self._raise_collision(fname + "_hal.h", [entry.node], self._nodes_of(files[fname]))
            files[fname] = identity

    def _nodes_of(self, identity: Identity) -> List[Any]:
        scope, key, sig = identity
        return self._groups[(scope, key)][sig]

    @staticmethod
    def _raise_collision(name: str, nodes_a: List[Any], nodes_b: List[Any]) -> None:
        paths_a = ", ".join(n.get_path() for n in nodes_a)
        paths_b = ", ".join(n.get_path() for n in nodes_b)
        raise HalTypeCollisionError(
            f"Cannot generate a unique C++ name for '{name}': it would be used by both "
            f"[{paths_a}] and [{paths_b}], which render differently. "
            f"Rename one of the definitions or use --per-instance.")

    def _fill_entries(self) -> None:
        for entry in self._entries.values():
            node: Any = entry.node
            entry.child_addrmaps = self._unique(
                node.halchildren(HalAddrmapNode, skip_buses=self.skip_buses))
            entry.direct_regs = self._unique(node.halchildren(HalRegNode, skip_buses=self.skip_buses))
            regfiles_pre: List[Any] = list(node.haldescendants(HalRegfileNode, skip_buses=self.skip_buses))
            entry.regfile_regs = self._unique(
                (r for rf in regfiles_pre for r in rf.halchildren(HalRegNode)),
                exclude={r.cpp_type_name for r in entry.direct_regs})
            entry.regfiles = self._unique(
                node.haldescendants(HalRegfileNode, in_post_order=True, skip_buses=self.skip_buses))
            entry.mems = self._unique(node.halchildren(HalMemNode, skip_buses=self.skip_buses))

    @staticmethod
    def _unique(nodes, exclude=()) -> list:
        seen = set(exclude)
        result = []
        for n in nodes:
            name = n.cpp_type_name
            if name not in seen:
                seen.add(name)
                result.append(n)
        return result

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def resolve(self, node: HalBaseNode) -> str:
        """Returns the C++ type name of ``node``'s class."""
        if not isinstance(node, (HalAddrmapNode, HalRegNode, HalRegfileNode, HalMemNode)):
            return node.base_type_key
        name = self._names.get(self._identity(node))
        if name is None:
            # Not part of the collected hierarchy (e.g., a flattened bus)
            return self._key(node)
        return name

    @property
    def addrmaps(self) -> List[AddrmapEntry]:
        """Addrmap classes to emit, one header each, in emission order (pre-order of
        first encounter, top-level addrmap last)."""
        return list(self._entries.values())
