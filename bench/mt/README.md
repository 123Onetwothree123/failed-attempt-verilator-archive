# MT measurement, correctness and benchmark tools

All scripts run from the worktree root.

| file | purpose |
|---|---|
| `trace_active.py` | parse `GSIM_MT_TRACE` binaries; emit pass/phase summaries |
| `dag.py` | independent group-DAG, level, fanout, field, partition analysis |
| `sim_partition.py` | replay contiguous / block-cyclic / stratified / hot partitions against the activation trace; predict wall |
| `barrier_bench.cpp` | spin / dissemination / condition-variable barrier microbench |
| `verilator_mt.sh` | build/run isolated Verilator `--threads N` variants |
| `common.py` | locks, core sets, `/usr/bin`-free timing helper, golden fields |
| `build_t1.sh` | frozen T=1 reference: `maskor` + g192, plain `-O3`, clang (Gate) or gcc |
| `check_mt.py` | 200k prefix + full golden check, bisect to the first bad cycle |
| `ab_mt.py` | fair interleaved prototype-vs-Verilator A/B by thread count |

Raw traces and models live under `out/mt/` (gitignored, ~600 MB):

- `out/mt/trace_prefix_200k.bin`: 200 k-cycle full-edge activation trace
  (217 MB).
- `out/mt/trace_full_count.bin`: full-image counter + eval/pair histogram
  trace (71 MB).
- `out/mt/model_prof/`: the `--profile-mt full` generated model.

`sim_partition.py --extended` adds the block-cyclic, stratified and hot owner
maps and writes `final_candidates` into the output JSON. `verilator_mt.sh`
builds with `NPROC_MAX=24` (the Makefile otherwise clamps `--threads` to
`nproc`), uses `build.lock` for builds, and wraps each timed round in
`bench.lock` with the per-T core set.

The current baseline is Stage 4b `maskor` + g192 (795 groups, 100 activity
words). The owner maps for T=2/4/8 are in `bench/mt/partitions.json`; the T=4
candidate is also `bench/results/mt/owner_map_t4_k64.json` / `.txt`. M2 should
consume the owner array, not a K number (M2's `--partition blockcyclic`
interprets its argument as run length). The g320 files are historical.

Regenerate the traces with the commands in `MT-DESIGN.md` section 13.
`bench/results/mt/` holds the summaries, barrier medians, partition
simulation and Verilator logs that the design numbers come from.

## M3 correctness and A/B

`build_t1.sh` regenerates `out/mt/model_t1` from the tracked g192 EIR with
`--dirty-regs --activation maskor --lazy-pre --commit-changed` (P7) and builds
the T=1 reference with `-O3 -std=c++17`.  `CXX=clang++` (default) writes
`out/mt/npc_t1` and `bench/results/mt/t1.build.meta`; `CXX=g++` writes
`out/mt/npc_t1_gcc` and `t1_gcc.build.meta`; `T1_SKIP_CODEGEN=1` reuses the
model.  The model source is compiler-independent and must stay
`model.cpp` sha `da14bec0...` (the script fails otherwise); the clang binary is
the P7 Gate build, gcc is the cross-check.

`check_mt.py` runs the 200k prefix and the full image, compares every G1 field
and, on a mismatch, bisects with the prototype's max-cycles argument to the
first divergent cycle and saves the expected/observed UART window.  The
Verilator NPC has no cycle limit, so prefix checks are prototype-only.

`ab_mt.py` runs all (simulator, T) points once per round in a fixed order,
one at a time, under `flock bench.lock -c 'taskset -c <cores> ...'`.  It records
wall/user/sys (timestamps taken after the lock is acquired), `wait4` RSS, UART
sha/bytes, cycles, halt PC/code, trap, exit, binary sha, `.text` and model
source bytes.  Runs with `wall/user > 1.15` or `user/wall > T + 0.15` are
retried; a point whose wall spread exceeds 3% is re-measured as a new
interleaved batch.  Verilator points are refused unless the build meta/log
declares the requested `--threads N` and the meta sha matches the binary.

Every prototype point must declare both P7 flags (`--lazy-pre`,
`--commit-changed`) in its build meta (`generator`, `flags` or `model_flags`)
or via `--p7-flags [TAG:]T=FLAGS`; otherwise the run is refused with exit 3.
`--skip-p7-check` is diagnostics-only.

Points can carry a tag, so clang and gcc T=1 (and their T=4 MT builds) can be
measured in one interleaved run: `--proto clang:1=out/mt/npc_t1 --proto
gcc:1=out/mt/npc_t1_gcc ...`.  The compiler is read from the matching
`*.build.meta` (or set with `--compiler TAG=CXX`) and is printed in every
table; speedups are against the same compiler's T=1.  Published references
default to clang 4.583 s and gcc 5.063 s (P6), with `--published NAME=SECONDS`
to override.

G1 also requires bit-identical T=8 runs.  That is a correctness check, not a
timing point: `check_mt.py --bin 8=PATH` runs the 200k prefix and the full
image once each, on all eight cores `3,4,5,8,9,10,11,12` under `bench.lock`
(fewer than eight cores is refused).  The T=8 wall is reported as a single
run, never as a 3-round median; `ab_mt.py` refuses multi-round T=8 unless
`--allow-t8-rounds` is given.  If M2 has no T=8 binary, G1 T=8 is uncovered.
