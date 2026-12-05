# Stage 3 P4 build matrix

- created: 2026-12-05T15:33:37.364160+00:00
- out root: `/home/abc/gsim-sv-proto-s4lead/bench/results/stage4/gate-matrix`
- baseline config: `O3`
- normalized baseline (wall / Verilator): 0.4172

`norm` = prototype wall / Verilator wall in the same interleaved A/B; `vs base` uses the norm ratio and is blank when no baseline A/B is available.

| config | kind | status | timing | wall s | min/max | vs Verilator | norm | vs base | cycles | .text B | RSS KiB | model src B | compile CPU s |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| O3 | plain | PASS | isolated | 5.257 | 5.242/5.286 | 2.397x | 0.4172 | +0.00% | 1510403 | 1406383 | 136396 | 8764761 | 53.034 |

## Configs

- `O3` (plain): `-O3 -std=c++17`

## Per-config reports

- `O3/report.md`, `O3/results.json`
