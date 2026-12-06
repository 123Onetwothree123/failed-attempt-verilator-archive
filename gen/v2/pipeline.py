"""v2 pipeline interfaces (design skeleton, not implemented).

The signatures are the contract in ``V2-DESIGN.md`` section G.  Nothing here
runs on the default path; ``emit`` is expected to raise until M2 lands.
"""

from __future__ import annotations


def normalize(eir, *, passes=()):
    """Return a copy of ``eir`` with v2 normalizations applied.

    ``passes`` is an ordered subset of:
      ``"ext-fold"``  extension folding (redundant zext/sext removal)
      ``"case"``      case-chain lowering annotations (tables/switch)
      ``"lazy-arm"``  single-use arm-only node inlining

    The returned document keeps the v1 EIR schema.  ``cases`` annotations live
    under ``eir["v2"]`` and must not change any semantic field.  The function
    must be a no-op for ``passes=()``.
    """
    raise NotImplementedError("M1: normalize()")


def plan(eir, groups, *, mode="gated", sink_gates=True, reg_buffer=True,
         case_min_len=8):
    """Build the derived execution plan (see ``gen/v2/IR.md``).

    ``mode``: ``"gated"`` keeps the v1 active-word model; ``"ungated"``
    evaluates every non-sink group in topological order every step and keeps
    activity bits only for side-effect sink gates.
    """
    raise NotImplementedError("M2: plan()")


def emit(eir, plan_obj, out_dir, *, header="model.h", source="model.cpp"):
    """Write a v2 ``model.h``/``model.cpp`` pair with the ``GsimModel`` ABI."""
    raise NotImplementedError("M2: emit()")


def run(eir_path, groups_path, out_dir, **opts):
    """normalize -> plan -> emit, returning the plan for the report."""
    import json

    with open(eir_path) as f:
        eir = json.load(f)
    with open(groups_path) as f:
        groups = json.load(f)
    eir = normalize(eir, passes=opts.get("passes", ()))
    p = plan(eir, groups, mode=opts.get("mode", "gated"),
             case_min_len=opts.get("case_min_len", 8))
    emit(eir, p, out_dir)
    return p
