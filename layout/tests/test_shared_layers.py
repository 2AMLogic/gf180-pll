#!/usr/bin/env python3
"""Guard: the gf180mcuD GDS layer table has exactly one literal definition.

``layout/pll_top/_layers.py`` owns every ``(layer, datatype)`` pair the
``layout/pll_top/*`` blocks draw or read from (issue #1149). Until it
existed the same 30 gf180mcuD pairs were hand-copied 123 times across 11
dictionaries in 9 files, each under a comment saying it was the same table
its siblings already cited, with no import, no derivation and no test
comparing any two -- so a mistyped pair in one copy (``(34, 0)`` where the
pin purpose ``(34, 10)`` belongs) would surface only as an LVS or DRC
failure on that one block. These tests fail if a block re-types a pair.

The scan is by *shape*, not by name: a dict literal with an ``(int, int)``
tuple value is a layer table whatever it is bound to, and the failure this
guards against is a fresh hand-copied table under a new name -- so it walks
every ``layout/pll_top`` module, not only the ones that carry a table today,
and flags one wherever it sits (module level, class body or function). The
watched names ``LAYER`` / ``LABEL_LAYER`` / ``METAL_LAYERS`` /
``FORBIDDEN_LAYERS`` / ``_EXTRA_LAYER`` are kept complete too: every
module-level binding of one must be listed in ``TABLES`` (built from
``_layers``) or ``ALIASES`` (bound to another module's table), so a new
table cannot appear under a watched name without its contents being pinned.

``GOLDEN`` is the one place a second copy of the pairs is wanted: the
independent oracle ``_layers.LAYERS`` must equal exactly (keys and values),
and every block table is checked against it *through* ``LAYERS`` in the
order the block lists its layers -- an order a ``Canvas`` turns into
``klayout.db`` layer indexes, hence into GDS byte order.

    python3 -m unittest discover -s layout/tests -t layout/tests -v
"""

from __future__ import annotations

import ast
import importlib
import unittest

from _env import LAYOUT_DIR

PLL_TOP_DIR = LAYOUT_DIR / "pll_top"
LAYERS_PATH = PLL_TOP_DIR / "_layers.py"

# Every gf180mcuD pair the blocks use, independently typed from the PDK's
# own layer map (layers_def.drc / layers_definitions.lvs / gf180mcu.map).
GOLDEN: dict[str, tuple[int, int]] = {
    "boundary": (0, 0),
    "nwell": (21, 0),
    "comp": (22, 0),
    "poly2": (30, 0),
    "pplus": (31, 0),
    "nplus": (32, 0),
    "contact": (33, 0),
    "metal1": (34, 0),
    "metal1_label": (34, 10),
    "via1": (35, 0),
    "metal2": (36, 0),
    "metal2_label": (36, 10),
    "via2": (38, 0),
    "via3": (40, 0),
    "via4": (41, 0),
    "metal3": (42, 0),
    "metal3_label": (42, 10),
    "metal4": (46, 0),
    "metal4_label": (46, 10),
    "sab": (49, 0),
    "dualgate": (55, 0),
    "resistor": (62, 0),
    "fusetop": (75, 0),
    "metal5": (81, 0),
    "metal5_label": (81, 10),
    "res_mk": (110, 5),
    "cap_mk": (117, 5),
    "mim_l_mk": (117, 10),
    "mos_cap_mk": (166, 5),
    "lvpwell": (204, 0),
}

WATCHED = frozenset({"LAYER", "LABEL_LAYER", "METAL_LAYERS", "FORBIDDEN_LAYERS", "_EXTRA_LAYER"})


def _named(*names: str) -> tuple[tuple[str, str], ...]:
    """``(key, layer)`` pairs for a table keyed by the layer's own name."""
    return tuple((name, name) for name in names)


_METALS = ("metal1", "metal2", "metal3", "metal4", "metal5")

# (module relative to layout/pll_top, attribute, the ``(key, layer)`` pairs
# it must hold, in order -- the exact key set, order and values each table
# had as a hand-copied literal before issue #1149).
TABLES: list[tuple[str, str, tuple[tuple[str, str], ...]]] = [
    ("_canvas.py", "_EXTRA_LAYER", _named("via1", "metal2", "via2", "metal3")),
    (
        "divider_chain/devgen.py",
        "LAYER",
        _named(
            "comp", "poly2", "contact", "nplus", "pplus", "nwell", "metal1", "metal1_label",
            "via1", "metal2", "via2", "metal3",
        ),
    ),
    (
        "lock_detector/primitives.py",
        "LAYER",
        _named(
            "comp", "poly2", "contact", "nplus", "pplus", "nwell", "metal1",
            "via1", "metal2", "via2", "metal3",
            "metal1_label", "metal2_label",
        ),
    ),
    (
        "loop_filter/primitives.py",
        "LAYER",
        _named(
            "comp", "nwell", "poly2", "nplus", "pplus", "contact", "metal1",
            "via1", "metal2", "via2", "metal3", "via3", "metal4", "via4", "metal5",
            "metal1_label", "metal2_label", "metal3_label", "metal4_label", "metal5_label",
            "sab", "res_mk", "mos_cap_mk", "fusetop", "cap_mk", "mim_l_mk",
        ),
    ),
    ("loop_filter/primitives.py", "FORBIDDEN_LAYERS", _named("resistor", "dualgate", "boundary")),
    (
        "pfd_cp/devgen.py",
        "LAYER",
        _named(
            "comp", "poly2", "contact", "nplus", "pplus", "nwell", "metal1",
            "metal1_label", "metal2_label",
        ),
    ),
    ("pfd_cp/netcheck.py", "METAL_LAYERS", _named("metal1", "via1", "metal2", "via2", "metal3")),
    (
        "pfd_cp/rowgen.py",
        "LAYER",
        _named(
            "comp", "poly2", "contact", "nplus", "pplus", "nwell", "metal1",
            "via1", "metal2", "via2", "metal3",
            "metal1_label",
        ),
    ),
    (
        "top_level/extract.py",
        "LAYER",
        _named(
            "nwell", "comp", "poly2", "pplus", "nplus", "contact", "metal1",
            "via1", "metal2", "via2", "via3", "via4", "metal3", "metal4", "fusetop", "metal5",
            "res_mk",
        ),
    ),
    # Keyed by the metal's own name; each value is that metal's pin purpose.
    ("top_level/extract.py", "LABEL_LAYER", tuple((m, f"{m}_label") for m in _METALS)),
    (
        "vco/primitives.py",
        "LAYER",
        _named(
            "comp", "poly2", "contact", "nplus", "pplus", "nwell", "metal1",
            "via1", "metal2",
            "metal1_label", "metal2_label",
            "sab", "res_mk", "resistor", "boundary", "mos_cap_mk", "lvpwell",
        ),
    ),
]

# (module, attribute) bound at module level to another module's table:
# (module, attribute, source module, source attribute).
ALIASES: list[tuple[str, str, str, str]] = [
    ("pfd_cp/cp_array.py", "_EXTRA_LAYER", "_canvas.py", "_EXTRA_LAYER"),
    ("pfd_cp/cp_dumpbuf.py", "_EXTRA_LAYER", "_canvas.py", "_EXTRA_LAYER"),
]


def _is_int(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool)


def _is_layer_pair(node: ast.expr) -> bool:
    return isinstance(node, ast.Tuple) and len(node.elts) == 2 and all(_is_int(e) for e in node.elts)


def layer_table_literals(source: str) -> list[int]:
    """Line numbers of every dict literal holding an ``(int, int)`` pair."""
    found = [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Dict) and any(_is_layer_pair(v) for v in node.values)
    ]
    return sorted(found)


def watched_bindings(source: str) -> dict[str, ast.expr]:
    """Module-level ``NAME = value`` / ``NAME: T = value`` of a watched name."""
    out: dict[str, ast.expr] = {}
    for node in ast.parse(source).body:
        targets: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        for tgt in targets:
            if isinstance(tgt, ast.Name) and tgt.id in WATCHED:
                out[tgt.id] = node.value
    return out


def aliases_layers(value: ast.expr) -> bool:
    """``value`` builds on ``_layers`` (``subset``/``LAYERS``) and types no integer.

    A binding that reads ``_layers`` *and* carries a typed pair (a fallback,
    an override) is not an alias: the integer is the hand-copy this file
    exists to catch.
    """
    nodes = list(ast.walk(value))
    reads_layers = any(
        isinstance(n, ast.Attribute)
        and n.attr in {"subset", "LAYERS"}
        and isinstance(n.value, ast.Name)
        and n.value.id == "_layers"
        for n in nodes
    )
    return reads_layers and not any(_is_int(n) for n in nodes)


def _pll_top_modules() -> list[tuple[str, object]]:
    """``(relative path, Path)`` for every module under ``layout/pll_top``."""
    paths = sorted(PLL_TOP_DIR.rglob("*.py"))
    return [(str(p.relative_to(PLL_TOP_DIR)), p) for p in paths]


def _import(rel: str, testcase: unittest.TestCase) -> object:
    modname = rel[: -len(".py")].replace("/", ".")
    try:
        return importlib.import_module(modname)
    except ImportError as exc:  # optional deps (e.g. klayout) absent
        testcase.skipTest(f"cannot import {modname}: {exc}")


class SharedLayerTableTest(unittest.TestCase):
    def test_layers_table_matches_the_golden_copy(self) -> None:
        layers = importlib.import_module("_layers")
        self.assertEqual(dict(layers.LAYERS), GOLDEN)
        self.assertEqual(len(layers.LAYERS), 30)
        # One canonical order, by layer number then datatype, so the file
        # diffs cleanly when the PDK map moves.
        self.assertEqual(
            list(layers.LAYERS), [name for name, _ in sorted(GOLDEN.items(), key=lambda kv: kv[1])]
        )
        for name, gds in layers.LAYERS.items():
            self.assertIsInstance(gds, tuple, name)
            self.assertEqual(len(gds), 2, name)
            self.assertTrue(all(isinstance(v, int) and not isinstance(v, bool) for v in gds), name)

    def test_layers_holds_the_only_layer_table_literal(self) -> None:
        # Positive control first: the scanner sees the one legitimate table.
        self.assertEqual(len(layer_table_literals(LAYERS_PATH.read_text())), 1)
        offenders = {}
        for rel, path in _pll_top_modules():
            if rel == "_layers.py":
                continue
            found = layer_table_literals(path.read_text())
            if found:
                offenders[rel] = found
        self.assertEqual(
            offenders, {}, "gf180mcuD (layer, datatype) pair re-typed outside _layers.py"
        )

    def test_every_watched_binding_is_listed(self) -> None:
        listed = {(rel, attr) for rel, attr, _ in TABLES}
        listed |= {(rel, attr) for rel, attr, _, _ in ALIASES}
        found: set[tuple[str, str]] = set()
        for rel, path in _pll_top_modules():
            found |= {(rel, name) for name in watched_bindings(path.read_text())}
        self.assertEqual(
            found,
            listed,
            "a module-level LAYER/LABEL_LAYER/METAL_LAYERS/FORBIDDEN_LAYERS/_EXTRA_LAYER "
            "binding not listed in TABLES/ALIASES (or listed but gone)",
        )

    def test_block_tables_alias_layers(self) -> None:
        for rel, attr, _ in TABLES:
            with self.subTest(module=rel, table=attr):
                value = watched_bindings((PLL_TOP_DIR / rel).read_text()).get(attr)
                self.assertIsNotNone(value, f"{rel} no longer defines {attr}")
                assert value is not None
                self.assertTrue(
                    aliases_layers(value),
                    f"{rel}::{attr} must be built from _layers and type no integer: {ast.unparse(value)}",
                )

    def test_transitive_aliases_name_their_source(self) -> None:
        for rel, attr, src_rel, src_attr in ALIASES:
            with self.subTest(module=rel, table=attr):
                value = watched_bindings((PLL_TOP_DIR / rel).read_text()).get(attr)
                self.assertIsNotNone(value, f"{rel} no longer defines {attr}")
                assert value is not None
                self.assertEqual(ast.unparse(value), src_rel[: -len(".py")].replace("/", ".") + "." + src_attr)

    def test_block_tables_resolve_to_layers(self) -> None:
        layers = importlib.import_module("_layers")
        for rel, attr, expected in TABLES:
            mod = _import(rel, self)
            with self.subTest(module=rel, table=attr):
                table = getattr(mod, attr)
                self.assertEqual(
                    list(table.items()), [(key, layers.LAYERS[name]) for key, name in expected]
                )
                self.assertLess(
                    len(table),
                    len(layers.LAYERS),
                    f"{rel}::{attr} is the whole table, not a block's deliberate subset",
                )
        for rel, attr, src_rel, src_attr in ALIASES:
            with self.subTest(module=rel, table=attr):
                self.assertEqual(
                    list(getattr(_import(rel, self), attr).items()),
                    list(getattr(_import(src_rel, self), src_attr).items()),
                )

    def test_subset_returns_a_fresh_dict_in_caller_order(self) -> None:
        layers = importlib.import_module("_layers")
        table = layers.subset("metal1", "comp")
        self.assertEqual(list(table.items()), [("metal1", GOLDEN["metal1"]), ("comp", GOLDEN["comp"])])
        self.assertEqual(
            list(layers.subset("comp", "metal1").items()),
            [("comp", GOLDEN["comp"]), ("metal1", GOLDEN["metal1"])],
        )
        self.assertEqual(layers.subset(), {})
        with self.assertRaises(KeyError):
            layers.subset("metal1", "not_a_layer")
        # A block may annotate the table it gets without touching LAYERS or
        # a sibling's table.
        mine, theirs = layers.subset("comp"), layers.subset("comp")
        self.assertIsNot(mine, theirs)
        mine["comp"] = (0, 0)
        self.assertEqual(layers.LAYERS["comp"], GOLDEN["comp"])
        self.assertEqual(theirs["comp"], GOLDEN["comp"])

    def test_scanner_bites_on_synthetic_tables(self) -> None:
        self.assertEqual(layer_table_literals('LAYER = {"comp": (22, 0)}\n'), [1])
        self.assertEqual(layer_table_literals('LAYER: dict[str, tuple[int, int]] = {"comp": (22, 0)}\n'), [1])
        # Under a name nobody watches, nested in a class body or a function.
        self.assertEqual(layer_table_literals('ROUTING = {"via1": (35, 0), "metal2": (36, 0)}\n'), [1])
        self.assertEqual(layer_table_literals('class C:\n    LAYER = {"comp": (22, 0)}\n'), [2])
        self.assertEqual(layer_table_literals('def f():\n    return {"comp": (22, 0)}\n'), [2])
        # A partial spread is still a hand-copied fragment.
        self.assertEqual(layer_table_literals('LAYER = {"comp": (22, 0), **rest}\n'), [1])
        # One wrong pair beside two right ones, on the line it sits on.
        self.assertEqual(
            layer_table_literals(
                'LAYER = _layers.subset("comp")\nX = {"comp": (22, 0), "metal1": (34, 0), "metal1_label": (34, 0)}\n'
            ),
            [2],
        )
        # A pair typed as a post-hoc override is not a dict literal: the
        # runtime table check (test_block_tables_resolve_to_layers) is what
        # catches that one.
        self.assertEqual(layer_table_literals('LAYER = _layers.subset("comp")\nLAYER["comp"] = (0, 0)\n'), [])

    def test_scanner_ignores_non_layer_dicts(self) -> None:
        self.assertEqual(layer_table_literals('LAYER = _layers.subset("comp", "metal1")\n'), [])
        self.assertEqual(
            layer_table_literals('LABEL_LAYER = {m: _layers.LAYERS[f"{m}_label"] for m in METALS}\n'), []
        )
        self.assertEqual(layer_table_literals('_EXTRA_LAYER = _canvas._EXTRA_LAYER\n'), [])
        self.assertEqual(layer_table_literals('VIA_LAYERS = {"via1": ("metal1", "metal2")}\n'), [])
        self.assertEqual(layer_table_literals('LAYER = {"a": (1, 2, 3), "b": (1, 2.0), "c": (X, 0)}\n'), [])
        self.assertEqual(layer_table_literals('SIZE = {"w": 0.22, "h": (1,)}\n'), [])

    def test_alias_scanner_sees_through_a_typed_integer(self) -> None:
        alias = 'LAYER = _layers.subset("comp", "metal1")'
        typed = 'LAYER = {"comp": (22, 0)}'
        rides_along = 'LAYER = _layers.subset("comp") if x else {"comp": (22, 0)}'
        for source, expected in (
            (alias, True),
            (typed, False),
            (rides_along, False),
            ('LAYER = _layers.LAYERS["comp"]', True),
            ('LAYER = {m: _layers.LAYERS[f"{m}_label"] for m in METALS}', True),
            ('LAYER = {"comp": (22, 0)} or _layers.subset("comp")', False),
            ("LAYER = _canvas.LAYER", False),
        ):
            with self.subTest(source=source):
                (value,) = watched_bindings(source).values()
                self.assertEqual(aliases_layers(value), expected)


if __name__ == "__main__":
    unittest.main()
