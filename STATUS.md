# P8 status

Date: 2026-12-06. Branch `p8`, worktree `/home/abc/gsim-sv-proto-p8`,
base `e06d445` (= P7 frozen `2fa3411` + MT docs).

## State: complete; gate passed by P8-A

Frozen model source `da14bec0...` is unchanged. The two shipped builds are
compiler configurations:

| build | wall s | vs frozen | gate |
|---|---:|---:|---|
| plain `clang++ -O3 -std=c++17 -flto` | **3.7841** | 1.0256x vs 3.8809 | <= 3.80 PASS |
| `clang++ -O3 -std=c++17 -march=x86-64-v3 -fprofile-instr-use=<200k>` | **2.8703** | 1.0344x vs 2.9688 | <= 2.91 PASS |

PGO is workload-specific (profile = first 200k cycles of the primary NPC
image), same training regime as the frozen GCC PGO reference. `-march=v3`
is host-specific (x86-64-v3); `-march=v4` SIGILLs on this AVX-512-less
Arrow Lake CPU. `-march=native` is worse than v3. BOLT skipped: no `perf`,
`llvm-bolt` or `perf2bolt` anywhere on the host.

Correctness on finalists: full UART `0a299bbf...` (1,510,403 cycles, good
trap), 200k prefix `1d40202d...`, second image `9a43e64a...`; RSS
135.9-136.3 MB; `.text` 1,004,785 B plain-LTO / 1,433,321 B PGO+v3.

## Item ledger

| item | result | action |
|---|---|---|
| P8-A compiler | plain `-flto` +1.77%; clang PGO +31% (not the P6 +0.24%); PGO+v3 +1.65% over PGO; GCC march -2%; PGO+LTO -5% | **KEEP** build flags |
| P8-B act-batch | k=4 +1.11% isolated (5 rounds), but +0.21% under LTO, -1.67% under PGO+v3 | not shipped; patch kept |
| P8-C always-active | 8 groups at 99.75% full-image rate, bodies 7.4-13.1 KB; unconditional execution -0.63% | reverted |
| P8-D field compression | all-narrow -20.4%, cold -0.15%, narrow+fanout1 -11.5%; class-0 storage only 41 KB / 136 MB | reverted |

## Artifacts

- `P8-PROGRAM.md`, `P8-REPORT.md` (full tables and reasoning).
- `bench/p8_build_a.sh` (reproducible compiler matrix; flock + cores 13,14).
- `bench/p8_ab.py` (interleaved full-image A/B, core 13, `wall/user < 1.15`).
- `bench/p8_c_analyze.py`, `bench/p8_b_census.py`, `bench/p8_d_census.py`,
  `bench/p8_act_census.py` (read-only statistics).
- `bench/p8-codegen-experiments.patch` (B/C/D prototypes, default-off; not
  applied to the branch).
- `bench/results/p8/` raw A/B JSON + UARTs; generated models and binaries
  under `out/p8/` (not committed).

## Next

Nothing to pursue on the single-thread line: the model is frozen and the
remaining 2.6% / 3.4% is compiler selection. If a future workload changes the
PGO training set, retrain; otherwise ship `-flto` plain and the v3 PGO build.

---

# P13 status: front-end distortion census

Date: 2026-12-06. Branch `p13`, worktree `/home/abc/gsim-sv-proto-p13`.
Read-only measurement; no product code or default codegen changed.
Full report: `FE-CENSUS.md`.

## State: complete

GSIM **can** dump its graph. `--dump --dump-json --dump-assign-tree
--dump-stages=TopoSort` gives 144,178 nodes / 183,568 edges with ops, widths
and signs. `TopoSort` is the first complete stage; the `Init` dump only has
source supernodes (1,142 reg sources, inputs, outputs) and undercounts ops by
~3 orders of magnitude. `Final` is used for resolved widths and post-opt
counts.

| Stage | Primitive data ops |
|---|---:|
| GSIM TopoSort (raw FIRRTL) | 92,268 |
| Verilator AST (pre-extract) | 102,554 (+11.1%) |
| v1 raw extract | 157,482 (+70.7%) |
| v1 pruned (EIR input) | 92,418 (+0.2%) |
| EIR inline instances | 126,536 (+36.9% vs pruned) |
| GSIM Final (post-opt) | 43,715 (-52.6% vs TopoSort) |

- Composition (pruned v1 / FIRRTL): `eq` 2.21x, `mux+when` 1.39x,
  `extend` 24.2x, `slice` 0.39x, `add` 0.94x. Total size converges; the mix
  does not.
- Case decode: 64.1% of pruned v1 muxes select on `eq(x, const)`; 97.8% of
  `eq` ops compare against constants.
- EIR duplication: 34,118 extra inline instances, 81.3% are `mux`+`eq`.
- Support: 2.57x names / 1.90x bits vs FIRRTL; v1 has 2.37x more register
  variables (2,707 vs 1,142), 977 of them split vector elements.
- `_GEN_`: 1,405 pruned v1 wire names, 0 structural reads, 0 FIRRTL names.
  A `_GEN_` merge pass has no target.

## Artifacts

- `FE-CENSUS.md` (tables, conclusions, repro commands)
- `bench/p13_fe_census.py`, `bench/p13_attrib.py`, `bench/p13_report.py`
- `bench/results/p13/*.json` (small)
- Raw GSIM dumps (not committed): `/home/abc/p13/gsim_topo/`,
  `/home/abc/p13/gsim_final/`

## Recommendation

Priority: (1) case/one-hot normalization (upper bound -21.9% EIR op traffic;
gating trade-off must be measured), (2) implicit-width / extension folding
(-9.8%, no node change), (3) slice/concat chain merging (small, no gating
change). Do not build a `_GEN_` merge pass.

---

# P14 status: case/one-hot normalization

Date: 2026-12-06. Branch `p14`, worktree `/home/abc/gsim-sv-proto-p14`,
base P13 `8799d57`. Full report: `P14-REPORT.md`.

## State: complete; gate passed by P14-B

| item | full NPC | prefix | second image | action |
|---|---:|---:|---:|---|
| P14-B `casefold` (B2) | **+7.89%** | +4.34% | +6.15% | **KEEP** opt-in |
| P14-B predicate extraction | -8.6% vs B2 | - | - | not shipped |
| P14-A `extfold` alone | -0.2% | - | - | opt-in only |
| P14-A+B | -4.2% vs B2 | - | - | not shipped |
| P14-C | no candidates | - | - | negative |

B2 on the frozen N1 IR: v1 98,475 -> 74,809 ops (vars 23,013 -> 19,082);
EIR F 126,536 -> 79,531
(-37.1%); M 9,324 -> 9,208; groups 795 -> 525; cut 24,553 -> 22,972;
`.text` 1,004,785 -> 906,337. Casefold removes 3,906 identity casez chains
(23,436 eq/mux ops); DCE drops 3,931 case wires.

Full NPC is 7 both-order interleaved rounds (median 1.0789, min 1.0444, max
1.1068, all `wall/user < 1.06`). Same-binary control: 1.0007 (0.994-1.013).
Prefix is 5 rounds; second image `coremark5` is 3 rounds.

P14-A removes 12,141 zext (F 114,450, -9.55%) but is wall-neutral, and with B
it is 4.2% slower than B alone because the removed casts were materialization
boundaries (executed ops/cycle 16,484 vs 16,299). P14-C census after B:
dead/duplicate/constant candidates 0; 2 non-identity full case chains remain;
`patterns`/`bits` change <0.03%. Counting from the raw extract, N1 DCE plus
casefold is 163,621 -> 74,809 = -54.3%, above GSIM's -52.6%.

## Reproduce

```sh
python3 -m gen.opt.run_opt \
  --ir /home/abc/gsim-sv-proto/out/stage1/npc-n1.ir.json \
  --out out/p14/b2.opt.ir.json \
  --passes casefold,fold,simplify,cse,dce
python3 bench/p14_build.py \
  --ir /home/abc/gsim-sv-proto/out/stage1/npc-n1.ir.json \
  --out out/p14/mem-b2 --passes casefold,fold,simplify,cse,dce
python3 bench/p14_ab.py --baseline out/p14/mem-base/npc \
  --candidate out/p14/mem-b2/npc --rounds 7 --cpu 23 \
  --out bench/results/p14/final3-full-base-b2
```

Tests: `python3 tests/expr/run_tests.py` and `python3 tests/run_all.py` PASS.

## Memory

All builds `memguard.sh 8`, all runs `memguard.sh 6`, one at a time under
`build.lock`/`bench.lock`. Model peak RSS 136,076 KB; build peak RSS
499,484 KB (baseline compile); lowest MemAvailable 9.15 GB.

## Default recommendation

Casefold is safe and worth making the default normalization, but P14 leaves
the shipped `out/eir/npc.eir.json` and release artifacts untouched (opt-in).
To adopt it, re-freeze the N1-derived IR/EIR/groups with the pass and rerun the
release gate.

---

## P14 closeout: default and combined gate

`casefold` is the default model source. Frozen artifacts:
`out/stage1/npc-n1-casefold.ir.json` (74,809 ops), `out/eir/npc.eir.json`
(F=79,531 M=9,208), `out/eir/npc.groups.g192.json` (525 groups).
`model.cpp` is 5,574,220 B, sha256
`09339be5...b9337c`; prefix/full/CoreMark5 are bit-identical and the P14
differential suite passes. `pipeline.py` lists casefold in the default
registry; extfold stays opt-in.

| config | microbench | variant 4x | CoreMark 5 | vs GSIM primary |
|---|---:|---:|---:|---:|
| plain + casefold | 3.6612 | 4.1746 | 13.9594 | 0.785x |
| BOLT + casefold | 2.8752 | 3.2625 | 10.8602 | 0.999x |
| PGO + casefold | **2.7797** | **3.1565** | **10.4795** | **1.033x** |
| GSIM | 2.8722 | 3.2097 | 10.8843 | 1.000x |

PGO beats GSIM on the primary and CoreMark with non-overlapping intervals;
BOLT ties GSIM. PGO profile = primary 200k; CoreMark/variant are cross-image.
Release gate passed (PGO <= 2.83 s); `RELEASE.md`/`release/benchmark.md`
updated. Raw gate JSONs are under `bench/results/p14/gate-*`.
