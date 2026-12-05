# Release package: GSIM-style NPC model

This is the P5 release package for the offline GSIM-style backend. It builds
and runs the generated C++ model on the NPC images used by the project and
records a compiler- and reference-matched benchmark table. It is not an
upstream Verilator feature and does not change any upstream default.
Multi-threading is an opt-in extra (`--threads N`); the single-thread model
remains the default and the default performance claim.

Product configuration:

- g192 groups (`out/eir/npc.groups.g192.json`), 795 groups, cap-ops 192.
- `--activation=maskor`.
- P7 flags `--lazy-pre --commit-changed`; they are the codegen default at
  master `597f6ac`, and the release build script passes them explicitly for
  clarity and for older trees.
- Plain default compiler: `clang++ -O3 -std=c++17`.
- Backup: GCC PGO (`g++ -O3 -std=c++17`, profile-generate, 200k-cycle
  training on the primary image, profile-use).

## Reproduce

```sh
# Plain release binary (clang, default)
./release/build.sh

# GCC PGO backup (workload-specific profile, primary image, first 200k cycles)
./release/build.sh --pgo

# Correctness/run check
./release/run.sh out/release/npc \
  /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin \
  --uart-out /tmp/npc.uart --golden bench/data/stage2_golden_uart.bin \
  --cycles 1510403
```

`build.sh` accepts `--gcc` for GCC plain and `--regenerate` to rerun codegen.
`MODEL`, `EIR`, `GROUP_FILE`, `OUT`, `BUILD_LOCK` and `TRAIN_*` are environment
overrides.

### Multi-threaded build (opt-in)

```sh
# Default: T=1, unchanged layout ($OUT/model, $OUT/npc)
./release/build.sh --threads 1

# T=2: $OUT/model_t2, $OUT/npc_t2.  For NPC the script defaults to the
# least-bad skew owner map (not a speedup point) when no --partition is given.
./release/build.sh --threads 2 --partition bench/mt/owner_map_t2_skew.json

# Run under a user-supplied core set; --pin also sets GSIM_MT_PIN.
GSIM_MT_PIN=3,4 ./release/run.sh out/release/npc_t2 \
  /home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin \
  --pin 3,4 --uart-out /tmp/npc.uart \
  --golden bench/data/stage2_golden_uart.bin --cycles 1510403

# PGO + MT trains with the T=N binary itself and rebuilds the same path
TRAIN_CPUS=3,4 ./release/build.sh --pgo --threads 2
```

`release/build.sh` validates `--threads 1..8`, warns and falls back to `auto`
if a named owner-map file is missing, and leaves the T=1 source and binary
byte-identical. `release/run.sh --pin LIST` only exports `GSIM_MT_PIN`; the
caller still supplies the core set with `taskset`. T=4 has no validated NPC
owner map, so it defaults to `auto` and is unverified (possibly slower).
On a parallel-friendly synthetic design the same MT build scales to 2.85x at
T=4 and 3.07x at T=8 with bit-identical output (`SYNTH-MT.md`); the NPC
negative result is design-dependent, not a failure of the MT execution model.

### Same-thread comparison with Verilator

Primary image, NPC, `bench.lock`, 3-round medians (MT values from
`MT-REPORT.md`; T=1 from the release gate):

| T | GSIM wall s | Verilator same T s | ratio (Verilator / GSIM) |
|---|---:|---:|---:|
| 1 | 3.904 | 12.76 | 3.27x |
| 2 | 5.002 | 9.68 | 1.94x |
| 2 vs Verilator T=4 | 5.002 | 7.01 | 1.40x |

MT is slower than its own T=1 (0.780x) but still well ahead of Verilator at
the same or a higher thread count. It is released **opt-in** and is not part
of the default performance claim.

Model generation command used by the script:

```sh
python3 -m gen.eir.codegen --eir out/eir/npc.eir.json \
  --groups out/eir/npc.groups.g192.json --cap 192 --out out/release/model \
  --dirty-regs --activation=maskor --lazy-pre --commit-changed
```

## Results

See `release/benchmark.md`. Headline (primary image, 1,510,403 cycles):

| build | wall s | vs Verilator GCC | vs Verilator clang | vs GSIM |
|---|---:|---:|---:|---:|
| release plain (clang) | 3.8809 | 3.239x | 2.558x | 0.728x |
| release PGO (GCC) | 2.9688 | 4.234x | 3.344x | 0.952x |

The Verilator clang baseline is a fair-compiler rebuild of the Verilator
generated C++ model with `clang++ -O3`; see `release/verilator_clang.sh`.
It runs in 9.9288 s versus 12.5687 s for the prebuilt GCC Verilator binary.
The prototype-to-Verilator-clang ratio is therefore lower than the commonly
quoted prototype-to-prebuilt ratio; both are reported.

All three tested images pass UART/checksum/cycle correctness:

| image | cycles | plain clang | GCC PGO | best reference ratio (clang / PGO) |
|---|---:|---:|---:|---:|
| microbench | 1,510,403 | PASS | PASS | 2.558x / 3.344x |
| microbench variant | 1,685,195 | PASS | PASS | 2.513x / 3.229x |
| CoreMark 5 iter | 5,889,515 | PASS | PASS | 2.599x / 3.444x |

No tested image regressed by more than 3% against either release build. The
final gate and full tables are in `RELEASE.md` and `release/benchmark.md`.

## Files

- `build.sh` - model generation plus plain/GCC/PGO builds, with opt-in MT
  (`--threads N`, `--partition`, `--pin`).
- `run.sh` - run one image and check trap/cycles/UART golden; `--pin` sets
  `GSIM_MT_PIN` for MT binaries.
- `benchmark.md` - compiler-, flag- and image-labelled tables.
- `known-limitations.md` - scope, fairness caveats and negative results.
- `verilator_clang.sh` - rebuild the Verilator generated model with clang.
