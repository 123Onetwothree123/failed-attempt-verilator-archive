# M1 MT measurement tools

All scripts run from the worktree root.

| file | purpose |
|---|---|
| `trace_active.py` | parse `GSIM_MT_TRACE` binaries; emit pass/phase summaries |
| `dag.py` | independent group-DAG, level, fanout, field, partition analysis |
| `sim_partition.py` | replay contiguous / block-cyclic / stratified / hot partitions against the activation trace; predict wall |
| `barrier_bench.cpp` | spin / dissemination / condition-variable barrier microbench |
| `verilator_mt.sh` | build/run isolated Verilator `--threads N` variants |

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
