# M1 MT measurement tools

All scripts run from the worktree root.

| file | purpose |
|---|---|
| `trace_active.py` | parse `GSIM_MT_TRACE` binaries; emit pass/phase summaries |
| `dag.py` | independent group-DAG, level, fanout, field, partition analysis |
| `sim_partition.py` | replay contiguous partitions against the activation trace; predict wall |
| `barrier_bench.cpp` | spin / dissemination / condition-variable barrier microbench |
| `verilator_mt.sh` | build/run isolated Verilator `--threads N` variants |

Raw traces and models live under `out/mt/` (gitignored, ~600 MB):

- `out/mt/trace_prefix_200k.bin`: 200 k-cycle full-edge activation trace
  (217 MB).
- `out/mt/trace_full_count.bin`: full-image counter + eval/pair histogram
  trace (71 MB).
- `out/mt/model_prof/`: the `--profile-mt full` generated model.

Regenerate the traces with the commands in `MT-DESIGN.md` section 13.
`bench/results/mt/` holds the summaries, barrier medians, partition
simulation and Verilator logs that the design numbers come from.
