# Release benchmark tables

Final gate on frozen master `2fa3411` plus the P8 build configurations.
Product source is unchanged (`model.cpp` sha `da14bec0...`). All wall times
are seconds on one pinned core (core 7), interleaved inside a single
`bench.lock` trial, with `wall/user < 1.15` on every run. Ratios are
`reference / prototype`, so larger is faster for the prototype. Every cell is
a 5-round median (`min, max` in brackets).

Host: Intel Core Ultra 9 275HX, 24 cores, WSL2 kernel 6.18.33.1.
Compilers: clang 23.1.5, GCC 16.2.1.

## Builds

| build | compiler | flags | `.text` B | binary B | compile CPU s | RSS KiB |
|---|---|---|---:|---:|---:|---:|
| release plain | clang++ 23.1.5 | `-O3 -flto -std=c++17` | 1,004,785 | 1,071,792 | ~18 | 136,076 |
| release PGO, train A | clang++ 23.1.5 | `-O3 -std=c++17 -march=x86-64-v3`, 200k A profile | 1,433,305 | 1,521,936 | ~46 | 136,320 |
| release PGO, train B | clang++ 23.1.5 | same, 200k B profile | 1,257,913 | 1,345,808 | ~46 | 136,340 |
| release PGO, train C | clang++ 23.1.5 | same, 200k C profile | 1,293,657 | 1,378,576 | ~46 | 136,372 |
| GCC PGO backup | g++ 16.2.1 | `-O3 -std=c++17`, 200k profile (no march) | 1,451,865 | 1,536,784 | ~147 | 136,456 |
| GCC plain (reference) | g++ 16.2.1 | `-O3 -std=c++17` | 1,421,000 | 1,496,888 | 48.8 | 136,352-136,416 |
| Verilator GCC (prebuilt) | g++ 16.2.1 | NPC build, `-O3` | 1,853,308 | 2,458,248 | not measured | 139,256-139,336 |
| Verilator clang (fair) | clang++ 23.1.5 | model sources `-O3 -std=c++20`, GCC harness objects | 1,601,025 | 2,213,160 | 32.2 | 138,996-139,090 |
| GSIM | prebuilt | -- | -- | 878,064 | -- | 37,568 |

A = primary microbench, B = variant 4x, C = CoreMark 5. Each PGO build is
trained on the first 200,000 cycles of its own image. Clang PGO:
`-fprofile-instr-generate` -> train -> `llvm-profdata merge` ->
`-fprofile-instr-use`. GCC PGO: `-fprofile-generate` -> train ->
`-fprofile-use -fprofile-correction`.

Default model source: `model.cpp` 8,978,182 B, sha256
`da14bec0626b4ed05affd2c5a65f5eda5bdbe364a67603aad1ab4d2400b32398`
(g192 groups, maskor, `--lazy-pre --commit-changed`).

Release binary sha256:

- plain LTO `a185cec5f6534633894870bf2ab52a6c9e90e47550b2e4b048e92a83352eb1ad`
- clang PGO A `a153d65afb783b0b6b2ca36cb96b950a0e9be17dc489aedc721c22821a75de1d`
- clang PGO B `cafefbd2814ebdb26964a05ed7412899c3713f036434c3b797fd1c36e06a9ec5`
- clang PGO C `25d87e49aafbee95d1ecc49d9f87342c0352010bc65f3ef7db6c2517137d84c9`

## Image A: microbench

`microbench-riscv64gc-npc.bin` (30,456 B, sha256 `36410da9...b9ea9`),
1,510,403 cycles, UART 513 B sha256 `0a299bbf...7b76e5e`, halt
`0x80003aa6` code 0.

| build | wall s | min/max | vs V-GCC | vs V-clang | vs GSIM | correctness |
|---|---:|---|---:|---:|---:|---|
| Verilator GCC | 12.7857 | 12.7137/12.9285 | 1.000x | 0.784x | 0.226x | PASS |
| Verilator clang | 10.0221 | 10.0067/10.1272 | 1.276x | 1.000x | 0.288x | PASS |
| GSIM | 2.8844 | 2.8520/2.9197 | 4.433x | 3.475x | 1.000x | PASS |
| **release plain LTO** | **3.8888** | 3.8601/3.8939 | **3.288x** | **2.577x** | **0.742x** | PASS |
| **release clang PGO+v3 (A)** | **2.9266** | 2.9179/2.9347 | **4.369x** | **3.424x** | **0.986x** | PASS |

## Image B: microbench variant 4x

`bench/data/microbench_variant_test4x.bin` (18,896 B, sha256
`607ab683...915df`), 1,685,195 cycles, UART 310 B sha256
`9a43e64a...f47643`, halt `0x800017a6` code 0.

| build | wall s | min/max | vs V-GCC | vs V-clang | vs GSIM | correctness |
|---|---:|---|---:|---:|---:|---|
| Verilator GCC | 14.2873 | 14.0332/14.7759 | 1.000x | 0.783x | 0.224x | PASS |
| Verilator clang | 11.1907 | 11.0330/11.2690 | 1.277x | 1.000x | 0.286x | PASS |
| GSIM | 3.1952 | 3.1503/3.2256 | 4.471x | 3.502x | 1.000x | PASS |
| **release plain LTO** | **4.4294** | 4.3084/4.4487 | **3.226x** | **2.526x** | **0.721x** | PASS |
| **release clang PGO+v3 (B)** | **3.3462** | 3.2944/3.3720 | **4.270x** | **3.344x** | **0.955x** | PASS |

## Image C: CoreMark 5 iterations

`bench/data/coremark5-riscv64gc-npc.bin` (21,952 B, sha256
`b69ff1ab...972e9`), 5,889,515 cycles, UART 457 B sha256
`ee94ccc0...2ce35`, halt `0x80001daa` code 0. CoreMark reports
`CoreMark PASS`.

| build | wall s | min/max | vs V-GCC | vs V-clang | vs GSIM | correctness |
|---|---:|---|---:|---:|---:|---|
| Verilator GCC | 49.0245 | 48.3910/49.3606 | 1.000x | 0.785x | 0.220x | PASS |
| Verilator clang | 38.4791 | 38.0869/38.7077 | 1.274x | 1.000x | 0.281x | PASS |
| GSIM | 10.8036 | 10.7034/10.8234 | 4.538x | 3.562x | 1.000x | PASS |
| **release plain LTO** | **14.6358** | 14.4842/14.7477 | **3.350x** | **2.629x** | **0.738x** | PASS |
| **release clang PGO+v3 (C)** | **10.9538** | 10.9089/11.0073 | **4.476x** | **3.513x** | **0.986x** | PASS |

## PGO gain and regression check

| image | PGO vs plain LTO |
|---|---:|
| A primary | 24.74% |
| B variant | 24.45% |
| C CoreMark 5 | 25.16% |

P8 measured the same configurations at 3.7841 s and 2.8703 s on a faster host
state (core 13, 5 rounds); the plain binary is byte-identical. On the final
gate host both references and configs are 1-2% slower; absolute walls are not
comparable across sessions (frozen non-LTO clang measured 3.9589 s here,
3.8809 s in the prior gate, and Verilator GCC 12.7857 vs 12.5687 s).
Direct same-host A/B (5 rounds):

| comparison | baseline s | candidate s | speedup |
|---|---:|---:|---:|
| plain LTO vs frozen clang `-O3` | 3.9589 | 3.8912 | 1.0173x (+1.71%) |
| clang PGO+v3 vs GCC PGO | 3.0450 | 2.9352 | 1.0374x (+3.61%) |

No image x config regressed by more than 3%; no cell failed golden.

## PGO cross-training matrix (GCC PGO, frozen model)

Each GCC PGO binary is trained on the first 200,000 cycles of one image and
run on all three. A = primary microbench, B = variant, C = CoreMark 5. Cell
values are wall seconds with the gain against the GCC plain build of that test
image.

| train \ test | A | B | C |
|---|---:|---:|---:|
| A | 2.9812 (27.48%) | 3.3948 (27.12%) | 10.9640 (28.62%) |
| B | 2.9956 (27.13%) | 3.4126 (26.74%) | 10.9530 (28.69%) |
| C | 3.0062 (26.87%) | 3.4067 (26.86%) | 11.0889 (27.81%) |

GCC plain reference in that experiment: A 4.1108, B 4.6580, C 15.3602 s.
Against clang plain the cells gain 22.0-25.3%. No cell regressed or fell below
5%; see `release/known-limitations.md` for the weak workload-specific label.

## Raw data

- `bench/results/p5/p8-gate3-{primary,variant,coremark5}/ab.json`
- `bench/results/p5/p8-delta-{plain,pgo}/ab.json`
- `bench/results/p5/pgo-matrix-{primary,variant,coremark5}/ab.json`

Each directory keeps every round's stdout, stderr and UART file.
