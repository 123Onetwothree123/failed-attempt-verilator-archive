# Release benchmark tables

Final gate on frozen master `2fa3411`. All wall times are seconds on one
pinned core (core 7), interleaved inside a single `bench.lock` trial, with
`wall/user < 1.15` on every run. Ratios are `reference / prototype`, so
larger is faster for the prototype. Every cell is a 3-round median
(`min, max` in brackets).

Host: Intel Core Ultra 9 275HX, 24 cores, WSL2 kernel 6.18.33.1.
Compilers: clang 23.1.5, GCC 16.2.1.

## Builds

| build | compiler | flags | `.text` B | binary B | compile CPU s | RSS KiB |
|---|---|---|---:|---:|---:|---:|
| release plain | clang++ 23.1.5 | `-O3 -std=c++17` | 1,017,687 | 1,086,992 | 13.95 | 136,064-136,084 |
| release PGO, train A | g++ 16.2.1 | `-O3 -std=c++17`, 200k A profile | 1,451,865 | 1,536,784 | ~147 | 136,456 |
| release PGO, train B | g++ 16.2.1 | `-O3 -std=c++17`, 200k B profile | 1,452,649 | 1,536,784 | ~147 | 136,508 |
| release PGO, train C | g++ 16.2.1 | `-O3 -std=c++17`, 200k C profile | 1,459,481 | 1,540,968 | ~147 | 136,396 |
| GCC plain (reference) | g++ 16.2.1 | `-O3 -std=c++17` | 1,421,000 | 1,496,888 | 48.8 | 136,352-136,416 |
| Verilator GCC (prebuilt) | g++ 16.2.1 | NPC build, `-O3` | 1,853,308 | 2,458,248 | not measured | 139,256-139,336 |
| Verilator clang (fair) | clang++ 23.1.5 | model sources `-O3 -std=c++20`, GCC harness objects | 1,601,025 | 2,213,160 | 32.2 | 138,996-139,060 |
| GSIM | prebuilt | -- | -- | 878,064 | -- | 37,508-37,564 |

A = primary microbench, B = variant 4x, C = CoreMark 5. Each PGO build is
trained on the first 200,000 cycles of its own image.

Default model source: `model.cpp` 8,978,182 B, sha256
`da14bec0626b4ed05affd2c5a65f5eda5bdbe364a67603aad1ab4d2400b32398`
(g192 groups, maskor, `--lazy-pre --commit-changed`).

Release binary sha256:

- clang plain `b5bf25fdeefe92b5c7ef1b36d5b979faad7ff17d7453681d06e58cd2db9a2149`
- PGO A `87ac0e244b459f09b14d0fce2f6a620121f777660467a363e72f56f37f697939`
- PGO B `bca27f1b49c68f0908aa8a933d112537ddbc4286ca5a25d90b55a02b34222a83`
- PGO C `d6a61294bee0779b6a19db9cf339b4266af072ad8db9729d878e9097babb9577`

## Image A: microbench

`microbench-riscv64gc-npc.bin` (30,456 B, sha256 `36410da9...b9ea9`),
1,510,403 cycles, UART 513 B sha256 `0a299bbf...7b76e5e`, halt
`0x80003aa6` code 0.

| build | wall s | min/max | vs V-GCC | vs V-clang | vs GSIM | correctness |
|---|---:|---|---:|---:|---:|---|
| Verilator GCC | 12.5687 | 12.5514/12.5987 | 1.000x | 0.790x | 0.225x | PASS |
| Verilator clang | 9.9288 | 9.9029/9.9404 | 1.266x | 1.000x | 0.285x | PASS |
| GSIM | 2.8268 | 2.8199/2.8413 | 4.447x | 3.513x | 1.000x | PASS |
| **release clang plain** | **3.8809** | 3.8661/3.8905 | **3.239x** | **2.558x** | **0.728x** | PASS |
| release GCC plain | 4.0934 | 4.0906/4.0949 | 3.070x | 2.426x | 0.691x | PASS |
| **release GCC PGO (A)** | **2.9688** | 2.9657/2.9763 | **4.234x** | **3.344x** | **0.952x** | PASS |

## Image B: microbench variant 4x

`bench/data/microbench_variant_test4x.bin` (18,896 B, sha256
`607ab683...915df`), 1,685,195 cycles, UART 310 B sha256
`9a43e64a...f47643`, halt `0x800017a6` code 0.

| build | wall s | min/max | vs V-GCC | vs V-clang | vs GSIM | correctness |
|---|---:|---|---:|---:|---:|---|
| Verilator GCC | 13.9453 | 13.9349/13.9593 | 1.000x | 0.788x | 0.225x | PASS |
| Verilator clang | 10.9937 | 10.9493/10.9945 | 1.269x | 1.000x | 0.286x | PASS |
| GSIM | 3.1443 | 3.1314/3.1586 | 4.435x | 3.496x | 1.000x | PASS |
| **release clang plain** | **4.3740** | 4.3671/4.3772 | **3.188x** | **2.513x** | **0.719x** | PASS |
| release GCC plain | 4.6629 | 4.6462/4.6816 | 2.991x | 2.358x | 0.674x | PASS |
| **release GCC PGO (B)** | **3.4051** | 3.3847/3.4069 | **4.095x** | **3.229x** | **0.923x** | PASS |

## Image C: CoreMark 5 iterations

`bench/data/coremark5-riscv64gc-npc.bin` (21,952 B, sha256
`b69ff1ab...972e9`), 5,889,515 cycles, UART 457 B sha256
`ee94ccc0...2ce35`, halt `0x80001daa` code 0. CoreMark reports
`CoreMark PASS`.

| build | wall s | min/max | vs V-GCC | vs V-clang | vs GSIM | correctness |
|---|---:|---|---:|---:|---:|---|
| Verilator GCC | 48.4187 | 48.2574/48.4865 | 1.000x | 0.787x | 0.221x | PASS |
| Verilator clang | 38.1082 | 38.0594/38.1781 | 1.271x | 1.000x | 0.281x | PASS |
| GSIM | 10.7010 | 10.6788/10.7195 | 4.525x | 3.561x | 1.000x | PASS |
| **release clang plain** | **14.6650** | 14.6438/14.6800 | **3.302x** | **2.599x** | **0.730x** | PASS |
| release GCC plain | 15.3364 | 15.3354/15.3910 | 3.157x | 2.485x | 0.698x | PASS |
| **release GCC PGO (C)** | **11.0642** | 11.0455/11.1608 | **4.376x** | **3.444x** | **0.967x** | PASS |

## PGO gain against plain builds

| image | PGO vs clang plain | PGO vs GCC plain |
|---|---:|---:|
| A primary | 23.50% | 27.47% |
| B variant | 22.15% | 26.97% |
| C CoreMark 5 | 24.55% | 27.86% |

No image x config combination regressed: clang plain is 0.5-1.5% faster than
the previous P5 gate numbers, and PGO is within 0.9% (CoreMark +0.3%) of the
previous PGO gate numbers.

## PGO cross-training matrix

Each PGO binary is trained on the first 200,000 cycles of one image and run on
all three. A = primary microbench, B = variant, C = CoreMark 5. Cell values are
wall seconds with the gain against the GCC plain build of that test image.

| train \ test | A | B | C |
|---|---:|---:|---:|
| A | 2.9812 (27.48%) | 3.3948 (27.12%) | 10.9640 (28.62%) |
| B | 2.9956 (27.13%) | 3.4126 (26.74%) | 10.9530 (28.69%) |
| C | 3.0062 (26.87%) | 3.4067 (26.86%) | 11.0889 (27.81%) |

GCC plain reference in that experiment: A 4.1108, B 4.6580, C 15.3602 s.
Against clang plain the cells gain 22.0-25.3%. No cell regressed or fell below
5%; see `release/known-limitations.md` for the weak workload-specific label.

## Multi-threading (opt-in)

MT is not part of the default benchmark claim. It is built with
`release/build.sh --threads N`, which writes `model_tN` / `npc_tN` and links
with `-pthread -latomic`. For NPC, T=2 uses
`bench/mt/owner_map_t2_skew.json` and `--mt-absorb poll`. The merged-codegen
T=2 binary has `.text` 1,049,879 B (same as the MT report) and passes the full
golden image.

Primary image, same-thread comparison. GSIM walls are 3-round medians from
`MT-REPORT.md` / the release gate; Verilator walls are the isolated MT
baseline:

| T | GSIM wall s | Verilator same T s | ratio (Verilator / GSIM) |
|---|---:|---:|---:|
| 1 | 3.904 | 12.76 | 3.27x |
| 2 | 5.002 | 9.68 | 1.94x |
| 2 vs Verilator T=4 | 5.002 | 7.01 | 1.40x |

T=2 is 0.780x of its own T=1, so MT loses to the single-thread release on this
design; it still beats Verilator at the same thread count and at T=4. NPC T=4
and T=8 were not covered (stop rule after T=2), and T=4 has no validated owner
map. See `MT-REPORT.md` sections 4, 9 and 10 and `release/known-limitations.md`.

### Synthetic parallel design (design-effect evidence)

NPC's negative result is design-dependent. `SYNTH-MT.md` builds 32 independent
clocked banks (1024 levels each, no cross-bank value edges, 40,960 ops/cycle,
`cross_fields = 0`) and checks every output every cycle:

| T | cores | wall s | speedup | efficiency |
|---|---|---|---:|---:|---:|
| 1 | 3 | 0.7636 | 1.00x | 1.000 |
| 2 | 3,4 | 0.4420 | 1.73x | 0.864 |
| 4 | 3,4,5,8 | **0.2675** | **2.85x** | 0.714 |
| 8 | 3,4,5,8,9,10,11,12 | 0.2485 | 3.07x | 0.384 |

All T produce identical checksums (`0f9e4800`, stream `869527b47deb2583`,
final `d81edf40`). The g192 grouping gives 2.83x / 3.15x; a 1536-level variant
(61,440 ops/cycle) gives 3.09x / 4.02x. T=8 at 1024 levels is sync-bound
(0.95 us of work per slice); the larger variant confirms it. This is evidence
for the execution model, not a performance claim about NPC.

## Raw data

- `bench/results/p5/final2-primary/ab.json`
- `bench/results/p5/final2-variant/ab.json`
- `bench/results/p5/final2-coremark5/ab.json`
- `bench/results/p5/pgo-matrix-{primary,variant,coremark5}/ab.json`

Each directory keeps every round's stdout, stderr and UART file.
