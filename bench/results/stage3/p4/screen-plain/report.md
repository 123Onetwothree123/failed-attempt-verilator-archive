# Stage 3 P4 build matrix

- created: 2026-12-05T13:39:59.173385+00:00
- out root: `bench/results/stage3/p4/screen-plain`
- baseline config: `O3`
- normalized baseline (wall / Verilator): 0.4693

`norm` = prototype wall / Verilator wall in the same interleaved A/B; `vs base` uses the norm ratio and is blank when no baseline A/B is available.

| config | kind | status | timing | wall s | min/max | vs Verilator | norm | vs base | cycles | .text B | RSS KiB | model src B | compile CPU s |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| O2 | plain | PASS | uncontended | 6.215 | 6.215/6.215 | 2.081x | 0.4807 | -2.41% | 1510403 | 1469266 | 136416 | 8365868 | 53.341 |
| O3 | plain | PASS | CONTENDED | 12.213 | 12.213/12.213 | 2.131x | 0.4693 | +0.00% | 1510403 | 1410415 | 136288 | 8365868 | 56.427 |
| LTO | plain | PASS | CONTENDED | 12.118 | 12.118/12.118 | 2.142x | 0.4669 | +0.52% | 1510403 | 1396630 | 136340 | 8365868 | 53.242 |
| noplt | plain | PASS | CONTENDED | 12.428 | 12.428/12.428 | 2.297x | 0.4353 | +7.25% | 1510403 | 1410559 | 136380 | 8365868 | 57.006 |
| noexc | plain | PASS | CONTENDED | 13.700 | 13.700/13.700 | 1.912x | 0.5231 | -11.45% | 1510403 | 1410079 | 136444 | 8365868 | 62.853 |
| x86v2 | plain | PASS | CONTENDED | 13.203 | 13.203/13.203 | 2.044x | 0.4891 | -4.22% | 1510403 | 1411151 | 136440 | 8365868 | 64.762 |
| x86v3 | plain | PASS | CONTENDED | 13.802 | 13.802/13.802 | 1.925x | 0.5194 | -10.66% | 1510403 | 1411119 | 136468 | 8365868 | 74.829 |
| native | plain | PASS | CONTENDED | 7.176 | 7.176/7.176 | 2.322x | 0.4306 | +8.25% | 1510403 | 1409759 | 136376 | 8365868 | 66.058 |
| unroll | plain | PASS | CONTENDED | 13.361 | 13.361/13.361 | 1.208x | 0.8277 | -76.36% | 1510403 | 1430479 | 136412 | 8365868 | 62.608 |
| ipapta | plain | PASS | uncontended | 6.129 | 6.129/6.129 | 2.135x | 0.4683 | +0.22% | 1510403 | 1410415 | 136464 | 8365868 | 60.850 |
| novec | plain | PASS | uncontended | 6.259 | 6.259/6.259 | 2.087x | 0.4792 | -2.11% | 1510403 | 1458111 | 136504 | 8365868 | 59.736 |
| align32 | plain | PASS | uncontended | 6.171 | 6.171/6.171 | 2.131x | 0.4692 | +0.04% | 1510403 | 1411151 | 136404 | 8365868 | 59.910 |
| align64 | plain | PASS | uncontended | 6.643 | 6.643/6.643 | 1.987x | 0.5032 | -7.21% | 1510403 | 1412655 | 136408 | 8365868 | 60.569 |
| inl70 | plain | PASS | uncontended | 6.150 | 6.150/6.150 | 2.117x | 0.4723 | -0.63% | 1510403 | 1410415 | 136404 | 8365868 | 60.355 |
| inl400 | plain | PASS | uncontended | 6.192 | 6.192/6.192 | 2.121x | 0.4716 | -0.47% | 1510403 | 1410415 | 136380 | 8365868 | 60.657 |

## Configs

- `O2` (plain): `-O2 -std=c++17`
- `O3` (plain): `-O3 -std=c++17`
- `LTO` (plain): `-O3 -std=c++17 -flto`
  - LTO across model.cpp and npc_main.cpp; needs the GCC linker plugin
- `noplt` (plain): `-O3 -std=c++17 -fno-plt`
- `noexc` (plain): `-O3 -std=c++17 -fno-exceptions -fno-rtti`
  - model does not use exceptions or RTTI
- `x86v2` (plain): `-O3 -std=c++17 -march=x86-64-v2`
  - portable to x86-64 v2 (SSE4.2/POPCNT, 2009+)
- `x86v3` (plain): `-O3 -std=c++17 -march=x86-64-v3`
  - needs AVX2/BMI2 (2013+); not the portable default
- `native` (plain): `-O3 -std=c++17 -march=native`
  - HOST-SPECIFIC binary; not portable, do not ship
- `unroll` (plain): `-O3 -std=c++17 -funroll-loops`
- `ipapta` (plain): `-O3 -std=c++17 -fipa-pta`
- `novec` (plain): `-O3 -std=c++17 -fno-tree-vectorize`
- `align32` (plain): `-O3 -std=c++17 -falign-functions=32`
- `align64` (plain): `-O3 -std=c++17 -falign-functions=64`
- `inl70` (plain): `-O3 -std=c++17 --param max-inline-insns-single=70`
  - single-caller inline budget 70 (the -O2 default)
- `inl400` (plain): `-O3 -std=c++17 --param max-inline-insns-single=400`
  - single-caller inline budget 400 (the -O3 default is 200)

## Per-config reports

- `O2/report.md`, `O2/results.json`
- `O3/report.md`, `O3/results.json`
- `LTO/report.md`, `LTO/results.json`
- `noplt/report.md`, `noplt/results.json`
- `noexc/report.md`, `noexc/results.json`
- `x86v2/report.md`, `x86v2/results.json`
- `x86v3/report.md`, `x86v3/results.json`
- `native/report.md`, `native/results.json`
- `unroll/report.md`, `unroll/results.json`
- `ipapta/report.md`, `ipapta/results.json`
- `novec/report.md`, `novec/results.json`
- `align32/report.md`, `align32/results.json`
- `align64/report.md`, `align64/results.json`
- `inl70/report.md`, `inl70/results.json`
- `inl400/report.md`, `inl400/results.json`
