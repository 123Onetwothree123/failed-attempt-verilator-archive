# Stage 3 P4 build matrix

- created: 2026-12-05T13:39:59.171877+00:00
- out root: `bench/results/stage3/p4/isolated`
- baseline config: `O3`
- normalized baseline (wall / Verilator): 0.4680

`norm` = prototype wall / Verilator wall in the same interleaved A/B; `vs base` uses the norm ratio and is blank when no baseline A/B is available.

| config | kind | status | timing | wall s | min/max | vs Verilator | norm | vs base | cycles | .text B | RSS KiB | model src B | compile CPU s |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| O3 | plain | PASS | isolated | 6.114 | 6.091/6.140 | 2.137x | 0.4680 | +0.00% | 1510403 | 1410415 | 136404 | 8365868 | 59.627 |
| noplt | plain | PASS | isolated | 6.215 | 6.199/6.245 | 2.122x | 0.4712 | -0.68% | 1510403 | 1410559 | 136468 | 8365868 | 58.409 |
| LTO | plain | PASS | isolated | 6.092 | 6.038/6.096 | 2.144x | 0.4664 | +0.34% | 1510403 | 1396630 | 136452 | 8365868 | 55.084 |

## Configs

- `O3` (plain): `-O3 -std=c++17`
  - frozen chunk-4 model, plain -O3 gate candidate
- `noplt` (plain): `-O3 -std=c++17 -fno-plt`
  - portable optional add-on: direct GOT-free calls; no ISA change
- `LTO` (plain): `-O3 -std=c++17 -flto`
  - portable optional add-on; needs the GCC linker plugin

## Per-config reports

- `O3/report.md`, `O3/results.json`
- `noplt/report.md`, `noplt/results.json`
- `LTO/report.md`, `LTO/results.json`
