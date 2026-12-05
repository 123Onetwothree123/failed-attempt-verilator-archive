# Stage 3 P4 build matrix

- created: 2026-12-05T13:57:43.383678+00:00
- out root: `/home/abc/gsim-sv-proto-s3lead/bench/results/stage3/gate`
- baseline config: `O3`
- normalized baseline (wall / Verilator): 0.4691

`norm` = prototype wall / Verilator wall in the same interleaved A/B; `vs base` uses the norm ratio and is blank when no baseline A/B is available.

| config | kind | status | timing | wall s | min/max | vs Verilator | norm | vs base | cycles | .text B | RSS KiB | model src B | compile CPU s |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| O3 | plain | PASS | isolated | 6.144 | 6.067/6.157 | 2.132x | 0.4691 | +0.00% | 1510403 | 1410415 | 136468 | 8365868 | 59.142 |

## Configs

- `O3` (plain): `-O3 -std=c++17`

## Per-config reports

- `O3/report.md`, `O3/results.json`
