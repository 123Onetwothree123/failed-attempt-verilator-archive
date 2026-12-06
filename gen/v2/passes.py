"""V2-N normalization passes (gated execution model kept).

All passes are pure EIR-tree rewrites.  They never add fields, activation
edges or groups; they only remove work or replace a case chain by one table
dispatch.  ``v2_table`` is an internal tree op rendered by the v1 emitter when
``--v2-cases`` is given; ``lower_tables`` restores a v1-equivalent eq/mux chain
for flatten/interp equivalence tests.
"""

import copy

# Parent ops that resize an unsigned operand numerically: a zext directly under
# one of these is redundant.  concat/slice/replicate/zext/sext are width
# sensitive and are excluded.
_EXT_FOLD_PARENTS = frozenset((
    "add", "sub", "mul", "div", "mod", "and", "or", "xor", "not", "neg",
    "shl", "shr", "sar", "eq", "ne", "lt", "le", "gt", "ge",
    "logand", "logor", "lognot", "redand", "redor", "redxor", "mux",
))


def _is_const(t):
    return isinstance(t, dict) and "const" in t


def _is_leaf(t):
    return isinstance(t, dict) and ("node" in t or "const" in t)


def _const_int(t):
    return int(t["const"], 0)


def _const_tree(value, width, signed=False):
    value &= (1 << width) - 1 if width else 0
    return {"const": str(value), "width": width, "signed": bool(signed)}


def _walk_tree(t, visit):
    """Post-order rewrite. ``visit(parent, index, node)`` returns a node."""
    if not isinstance(t, dict) or _is_leaf(t):
        return t
    args = t.get("args", [])
    for i, a in enumerate(args):
        args[i] = _walk_tree(a, visit)
    return t


def _rewrite(tree, visit):
    if not isinstance(tree, dict) or _is_leaf(tree):
        return tree
    tree["args"] = [_rewrite(a, visit) for a in tree.get("args", [])]
    if tree.get("op") == "v2_table":
        tree["default"] = _rewrite(tree.get("default"), visit)
        return tree
    # visit sees the already-rewritten node
    repl = visit(tree, tree)
    return repl if repl is not None else tree


def _all_roots(eir):
    for n in eir["nodes"]:
        if n.get("expr") is not None:
            yield n, "expr"
    for s in eir["sinks"]:
        kind = s.get("kind")
        if kind == "mem_write":
            for k in ("addr", "data", "enable"):
                if s.get(k) is not None:
                    yield s, k
        elif kind in ("fwrite", "display"):
            for i, a in enumerate(s.get("args", ())):
                yield s, ("args", i)
            if s.get("enable") is not None:
                yield s, "enable"


def ext_fold(eir):
    """Drop redundant zext/sext. Returns stats."""
    stats = {"zext": 0, "sext": 0, "ur": 0}

    def visit(node, parent):
        op = node.get("op")
        if op in ("zext", "sext") and len(node.get("args", ())) == 1:
            arg = node["args"][0]
            # zext(zext(x)) / sext(sext(x)): the inner cast is redundant
            if (not _is_leaf(arg) and arg.get("op") == op
                    and len(arg.get("args", ())) == 1):
                stats[op] += 1
                return {"op": op, "width": node["width"],
                        "signed": op == "sext",
                        "args": [arg["args"][0]]}
            # equal width
            if not _is_leaf(arg) and arg.get("width") == node.get("width"):
                stats[op] += 1
                return arg
            if op == "zext" and _is_const(arg):
                stats["zext"] += 1
                return _const_tree(_const_int(arg), node["width"], False)
            if op == "sext" and _is_const(arg):
                v = _const_int(arg)
                w = int(arg["width"])
                if w and v & (1 << (w - 1)):
                    v -= 1 << w
                stats["sext"] += 1
                return _const_tree(v, node["width"], True)
        return None

    def visit_ur(node, parent):
        # parent-driven: drop zext args under value-resizing parents
        if node.get("op") not in _EXT_FOLD_PARENTS:
            return None
        args = node.get("args", [])
        for i, a in enumerate(args):
            if (isinstance(a, dict) and a.get("op") == "zext"
                    and not bool(a.get("signed", False))):
                inner = a["args"][0]
                if isinstance(inner, dict) and not bool(inner.get("signed", False)):
                    args[i] = inner
                    stats["ur"] += 1
        return None

    for container, slot in list(_all_roots(eir)):
        tree = container[slot] if not isinstance(slot, tuple) else container[slot[0]][slot[1]]
        for _ in range(3):
            before = dict(stats)
            tree = _rewrite(copy.deepcopy(tree), visit)
            tree = _rewrite(tree, visit_ur)
            if stats == before:
                break
        if isinstance(slot, tuple):
            container[slot[0]][slot[1]] = tree
        else:
            container[slot] = tree
    return stats


def _select_eq(t, eqsel):
    """Selector node id for mux(eq(x,c),..) or mux(<node eq>,..)."""
    if isinstance(t, dict) and "node" in t:
        return eqsel.get(t["node"])
    if not isinstance(t, dict) or t.get("op") != "eq":
        return None
    a = t.get("args", ())
    if len(a) != 2:
        return None
    for x, y in ((a[0], a[1]), (a[1], a[0])):
        if isinstance(x, dict) and "node" in x and _is_const(y):
            return (x["node"], _const_int(y))
    return None


def _chain(t, eqsel):
    """Consume a case chain. Returns (selector, [(idx, arm)], default) or None."""
    if not isinstance(t, dict) or t.get("op") != "mux":
        return None
    first = _select_eq(t.get("args", [None])[0], eqsel)
    if first is None:
        return None
    sel = first[0]
    cases = []
    default = None
    cur = t
    while True:
        args = cur.get("args", ())
        if len(args) != 3:
            return None
        s = _select_eq(args[0], eqsel)
        if s is None or s[0] != sel:
            return None
        cases.append((s[1], args[1]))
        nxt = args[2]
        if isinstance(nxt, dict) and nxt.get("op") == "mux":
            n2 = _select_eq(nxt.get("args", [None])[0], eqsel)
            if n2 is not None and n2[0] == sel:
                cur = nxt
                continue
        default = nxt
        break
    return (sel, cases, default)


def case_switches(eir, min_len=8, max_width=64, stats=None):
    """Replace case chains with one ``v2_switch`` dispatch."""
    if stats is None:
        stats = {}
    stats.update({"chains": 0, "ops_before": 0, "ops_after": 0,
                  "skipped_default": 0, "skipped_dense": 0,
                  "skipped_wide": 0})
    by_id = {n["id"]: n for n in eir["nodes"]}
    eqsel = {}
    for n in eir["nodes"]:
        a = n.get("expr")
        if isinstance(a, dict) and a.get("op") == "eq":
            r = _select_eq(a, {})
            if r is not None:
                eqsel[n["id"]] = r

    def make(node):
        if not isinstance(node, dict) or node.get("op") != "mux":
            return None
        c = _chain(node, eqsel)
        if c is None:
            return None
        sel, cases, default = c
        L = len(cases)
        if L < min_len:
            return None
        if int(node.get("width", 0)) > max_width:
            return None
        if int(by_id.get(sel, {}).get("width", 0)) > 64:
            stats["skipped_wide"] += 1
            return None
        idxs = sorted(i for i, _ in cases)
        if len(set(idxs)) != len(idxs):
            stats["skipped_dense"] += 1
            return None
        w = int(node["width"])
        stats["chains"] += 1
        stats["ops_before"] += 2 * L
        stats["ops_after"] += 1
        return {"op": "v2_switch", "width": w, "signed": False,
                "args": [{"node": sel}],
                "cases": [[i, copy.deepcopy(a)] for i, a in cases],
                "default": copy.deepcopy(default)}

    def rewrite(t):
        # top-down: consume the whole chain before descending, otherwise the
        # inner suffix would be rewritten first and the outer chain lost
        if not isinstance(t, dict) or _is_leaf(t):
            return t
        tab = make(t)
        if tab is not None:
            return tab
        if t.get("op") in ("v2_table", "v2_switch"):
            return t
        t["args"] = [rewrite(a) for a in t.get("args", [])]
        return t

    for container, slot in list(_all_roots(eir)):
        tree = container[slot] if not isinstance(slot, tuple) else container[slot[0]][slot[1]]
        tree = rewrite(tree)
        if isinstance(slot, tuple):
            container[slot[0]][slot[1]] = tree
        else:
            container[slot] = tree
    return stats


def lower_tables(eir):
    """Lower ``v2_table``/``v2_switch`` back to an eq/mux chain (tests)."""
    def mk_table(t):
        sel = t["args"][0]
        w = int(t["width"])
        selw = 1
        max_i = max(len(t["entries"]) - 1, 0)
        while (1 << selw) <= max_i:
            selw += 1
        acc = copy.deepcopy(t["default"])
        for i in range(len(t["entries"]) - 1, -1, -1):
            eq = {"op": "eq", "width": 1, "signed": False,
                  "args": [copy.deepcopy(sel), _const_tree(i, selw)]}
            acc = {"op": "mux", "width": w, "signed": bool(t.get("signed", False)),
                   "args": [eq, copy.deepcopy(t["entries"][i]), acc]}
        return acc

    def rewrite(t):
        if not isinstance(t, dict) or _is_leaf(t):
            return t
        t["args"] = [rewrite(a) for a in t.get("args", [])]
        if t.get("op") == "v2_table":
            return rewrite(mk_table(t))
        if t.get("op") == "v2_switch":
            sel = t["args"][0]
            w = int(t["width"])
            acc = copy.deepcopy(t["default"])
            cs = sorted(t["cases"], key=lambda kv: kv[0])
            for i, arm in reversed(cs):
                eq = {"op": "eq", "width": 1, "signed": False,
                      "args": [copy.deepcopy(sel), _const_tree(i, 32)]}
                acc = {"op": "mux", "width": w,
                       "signed": bool(t.get("signed", False)),
                       "args": [eq, copy.deepcopy(arm), acc]}
            return rewrite(acc)
        return t

    for container, slot in list(_all_roots(eir)):
        tree = container[slot] if not isinstance(slot, tuple) else container[slot[0]][slot[1]]
        tree = rewrite(copy.deepcopy(tree))
        if isinstance(slot, tuple):
            container[slot[0]][slot[1]] = tree
        else:
            container[slot] = tree
    return eir
