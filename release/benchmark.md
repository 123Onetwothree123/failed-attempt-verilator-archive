# Release benchmark tables

All numbers are wall seconds on one pinned core (core 7), interleaved inside a
single `bench.lock` trial, with `wall/user < 1.15` on every run. Ratios are
`reference / prototype`, so larger is faster for the prototype.

Host: Intel Core Ultra 9 275HX, 24 cores, WSL2 kernel 6.18.33.1.
Compilers: clang 23.1.5, GCC 16.2.1.

## Builds

| build | compiler | flags | `.text` B | binary B | compile CPU s | RSS KiB |
|---|---|---|---:|---:|---:|---:|
| release plain | clang++ 23.1.5 | `-O3 -std=c++17` | 1,017,687 | 1,086,992 | 13.95 | 135,964 |
| release backup PGO | g++ 16.2.1 | `-O3 -std=c++17`, 200k-cycle profile | 1,451,865 | 1,536,784 | 146.9 | 136,520 |
| GCC plain (reference) | g++ 16.2.1 | `-O3 -std=c++17` | 1,421,000 | 1,496,888 | 48.8 | 136,408 |
| Verilator GCC (prebuilt) | g++ 16.2.1 | NPC build, `-O3` | 1,853,308 | 2,458,248 | not measured | 139,320 |
| Verilator clang (fair) | clang++ 23.1.5 | model sources recompiled `-O3 -std=c++20`, GCC harness objects | 1,601,025 | 2,213,160 | 32.2 | 139,052 |
| GSIM | prebuilt | -- | -- | 878,064 | -- | 37,564 |

Model source: `model.cpp` 8,978,182 B, sha256
`da14bec0626b4ed05affd2c5a65f5eda5bdbe364a67603aad1ab4d2400b32398`
(g192 groups, maskor, `--lazy-pre --commit-changed`).

Release plain and PGO binaries:

- clang plain sha256 `b5bf25fdeefe92b5c7ef1b36d5b979faad7ff17d7453681d06e58cd2db9a2149`
- GCC PGO sha256 `87ac0e244b459f09b14d0fce2f6a620121f777660467a363e72f56f37f697939`

## Primary image

`microbench-riscv64gc-npc.bin` (30,456 B, sha256 `36410da9...b9ea9`),
1,510,403 cycles, UART 513 B sha256 `0a299bbf...7b76e5e`.

| build | wall s | vs Verilator GCC | vs Verilator clang | vs GSIM |
|---|---:|---:|---:|---:|
| Verilator GCC (prebuilt) | 12.6707 | 1.000x | 0.790x | 0.225x |
| Verilator clang (fair) | 10.0065 | 1.266x | 1.000x | 0.284x |
| GSIM | 2.8450 | 4.454x | 3.517x | 1.000x |
| **release plain (clang)** | **3.9006** | **3.248x** | **2.565x** | **0.729x** |
| **release PGO (GCC)** | **2.9946** | **4.231x** | **3.342x** | **0.950x** |

## Second image: microbench variant

`bench/data/microbench_variant_test4x.bin` (18,896 B, sha256
`607ab683...915df`), 1,685,195 cycles, UART 310 B sha256
`9a43e64a...f47643`.

| build | wall s | vs Verilator GCC | vs Verilator clang | vs GSIM |
|---|---:|---:|---:|---:|
| Verilator GCC | 14.1112 | 1.000x | 0.787x | 0.225x |
| Verilator clang | 11.1092 | 1.270x | 1.000x | 0.286x |
| GSIM | 3.1765 | 4.442x | 3.498x | 1.000x |
| **release plain (clang)** | **4.4412** | **3.177x** | **2.501x** | **0.715x** |
| **release PGO (GCC)** | **3.4289** | **4.115x** | **3.240x** | **0.926x** |

## Third image: CoreMark (5 iterations)

`bench/data/coremark5-riscv64gc-npc.bin` (21,952 B, sha256
`b69ff1ab...972e9`), 5,889,515 cycles, UART 457 B sha256
`ee94ccc0...2ce35`. Built from AbstractMachine CoreMark with
`ITERATIONS=5` (`coremark` tree, `ARCH=riscv64gc-npc`); CoreMark reports
`CoreMark PASS`.

| build | wall s | vs Verilator GCC | vs Verilator clang | vs GSIM |
|---|---:|---:|---:|---:|
| Verilator GCC | 49.0231 | 1.000x | 0.790x | 0.220x |
| Verilator clang | 38.7171 | 1.266x | 1.000x | 0.279x |
| GSIM | 10.8047 | 4.537x | 3.583x | 1.000x |
| **release plain (clang)** | **14.8220** | **3.308x** | **2.612x** | **0.729x** |
| **release PGO (GCC)** | **11.0297** | **4.445x** | **3.510x** | **0.980x** |

## Raw data

- `bench/results/p5/fair2-primary/ab.json`
- `bench/results/p5/fair2-variant/ab.json`
- `bench/results/p5/fair2-coremark5/ab.json`

Each directory keeps every round's stdout, stderr and UART file.

## PGO cross-training matrix

Each PGO binary is trained on the first 200,000 cycles of one image and run on
all three. A = primary microbench, B = variant, C = CoreMark 5. Cell values are
wall seconds with the gain against the GCC plain build of that test image.

| train \ test | A | B | C |
|---|---:|---:|---:|
| A | 2.9812 (27.48%) | 3.3948 (27.12%) | 10.9640 (28.62%) |
| B | 2.9956 (27.13%) | 3.4126 (26.74%) | 10.9530 (28.69%) |
| C | 3.0062 (26.87%) | 3.4067 (26.86%) | 11.0889 (27.81%) |

GCC plain reference per test image: A 4.1108, B 4.6580, C 15.3602 s.
Clang plain reference: A 3.8859, B 4.3741, C 14.6713 s. Against clang plain the
PGO cells gain 22.0-25.3%. No cell regressed or fell below 5%. Raw data:
`bench/results/p5/pgo-matrix-{primary,variant,coremark5}/ab.json`.
