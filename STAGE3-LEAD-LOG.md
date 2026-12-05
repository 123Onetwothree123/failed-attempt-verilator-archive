# Stage 3 lead log

## P3 (`p3-expr`, `c32f7b4`): negative, not merged

- Only candidate above 1% active ops was `slice(mux)` pushdown: A -8.44%
  (25,082 -> 22,965), source -14.7%, `.text` +2.83%, isolated 3-round A/B
  6.099 -> 6.347 s (**+4.07%**). Rejected.
- `zext/sext(slice)`, `mux` const/same-cond, `eq(x,const)`, const masks,
  differently-sized compares: 0 removable C++-visible ops (GCC already
  folds them), or < 1% active.
- Wide lanes: 61 wide nodes (55 at 65-128, 6 >128, max 1,017), ~55 wide
  helper calls/cycle, < 1% of wall. GCC 16 C++ rejects `_BitInt`; no wide
  backend change.
- **Implication for the cost model: A is not a wall proxy.** Removing 8.44%
  of measured A made the model slower because the removed ops were already
  contracted and the rewrite grew `.text`. Any A-based sub-cone prediction
  must be validated by an ablation or a prototype, and skipped work must be
  reported by op class, not just total ops.
- Kept: `bench/p3_census.py`, opt-in `--passes algebra` (default off), tests.
  Pulled only the `tests/eir_opt/eir_ref.py` path fix onto this branch.

## Measurement notes

- Isolated baselines differ by core: Stage 2's 5.924 s was core 2; P3's
  isolated core-4 baseline was 6.099 s (3% higher). Gate decisions use an
  interleaved A/B and the speedup vs Verilator measured in the same
  session, plus the absolute wall; both are reported.
