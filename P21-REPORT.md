# P21: Rocket baseline and EIR (Verilator / GSIM / EIR)

Status: baseline complete (Verilator -O1/-O3, GSIM -O1/-O3), EIR section added
below. Same RTL and same image on all sides: the ready-to-run Rocket design
shipped with GSIM.

## Inputs

| input | path | sha256 |
|---|---|---|
| RTL (Verilator) | `ready-to-run/difftest/TestHarness-rocket.sv` (7,837,085 B) | `3e4e7e45c450d3136a7aaf2bfc9fddce8afb95065c0d56bcae8cffeccf4db20c` |
| FIRRTL (GSIM) | `ready-to-run/TestHarness-rocket.fir` | `e8a348cb09ac9b31e92747c5db913c7674aea19554079b4b0d5e9eafafbfd480` |
| image | `ready-to-run/bin/microbench-rocket.bin` (28,136 B) | `cc223e1a1608d3a95c96e2eae87e058455765bee08179f98c6d4e230660f86bc` |

GSIM tree: `/home/abc/xiangshan-gsim-bench/gsim`, HEAD `1267f2f`;
used read-only. The working tree already had a local `Makefile` edit that
compiles `MODE=0` at `-O1` (upstream is `-O3`); this report keeps the tree
default as the "GSIM -O1" row and adds an explicit `-O3` row via
`PGO_CFLAGS=-O3`. No GSIM file was modified.

Host: Intel Core Ultra 9 275HX, WSL2 Linux 6.18.33.1, 23 GB RAM, clang 23.1.5,
Verilator 5.054. All runs pinned to one core (`taskset -c 0`), one build and
one bench at a time (`build.lock` / `bench.lock` + `memguard.sh`).

## The 2,000,000-cycle window

`emu/emu.cpp` stops at `CYCLE_MAX_PERF` only when `PERF` or `PERF_CYCLE` is
defined, and the check runs only at a progress checkpoint
(`CYCLE_MAX_SIM / 100`). Plain `make run` therefore runs 4.2 M cycles for
Rocket, not 2 M. Both sides here were built with

```
-DPERF_CYCLE -DCYCLE_MAX_SIM=2000000
```

so `CYCLE_MAX_SIM/100 == 20000`, the checkpoint at cycle 2,000,000 fires, and
the harness returns 0 at exactly 2,000,000 cycles. `CYCLE_MAX_SIM` also sets
the progress percentage only; it does not change simulation behaviour.

Also note: `/usr/bin/time` is not installed in this image, so every make
invocation was passed `TIME=` and wall/RSS were measured externally. Without
the override the unmodified Makefile fails with
`/bin/bash: /usr/bin/time: No such file or directory`.

## Build results

Measured around each make invocation; peak RSS is the sampled RSS of the whole
process tree.

| stage | wall s | peak RSS MiB | notes |
|---|---:|---:|---|
| Verilator elaborate + codegen | 4.44 | 218 | 22 MB C++ in 18 files; Verilator reports 3.5 s / 187 MB internally |
| Verilator C++ `OPT_FAST=-O1` | 11.20 | 456 | clang 23, `-j2` |
| Verilator C++ `OPT_FAST=-O3` | 10.08 | 451 | same generated model, separate build dir |
| GSIM compiler (clang `-O3`) | 17.30 | 392 | 24 parser/source objects |
| GSIM FIRRTL to C++ (Rocket) | 7.28 | 1420 | 32 MB C++ in 24 files + 1 MB header; internal `Timer.main().total = 6317 ms` |
| GSIM emu `-O1` | 7.48 | 306 | 26 objects incl. generated model |
| GSIM emu `-O3` | 10.64 | 322 | second build dir incl. its own gsim compiler build (22.8 s total) |

No step reached the 30 min / 10 GB guard. Rocket is small enough that the
Verilator model is 22 MB of C++ and the GSIM model 32 MB; the earlier NPC
model was ~1.4 M ops, so these build numbers are not representative of NPC.

## Run results

Medians of 3 runs, each exactly 2,000,000 cycles. `sim` is the harness's own
interval (set after reset, before the loop); `wall` is the whole make
invocation including model construction, image mmap and make startup. `kc/s`
is `2e6 / sim`.

| config | sim s | kc/s | wall s | peak RSS MiB |
|---|---:|---:|---:|---:|
| Verilator -O1 | 17.453 | 114.6 | 18.340 | 281 |
| Verilator -O3 | 17.621 | 113.5 | 18.601 | 284 |
| GSIM -O1 | 2.273 | 879.9 | 5.526 | 88 |
| GSIM -O3 | 2.235 | 894.9 | 5.495 | 88 |

Per-run values:

| run | sim s | kc/s | wall s | RSS MiB |
|---|---:|---:|---:|---:|
| V-O1 r1 | 17.456 | 114.6 | 18.340 | 277 |
| V-O1 r2 | 17.453 | 114.6 | 18.356 | 281 |
| V-O1 r3 | 17.441 | 114.7 | 18.315 | 281 |
| V-O3 r1 | 17.621 | 113.5 | 18.601 | 284 |
| V-O3 r2 | 17.730 | 112.8 | 18.693 | 284 |
| V-O3 r3 | 17.591 | 113.7 | 18.535 | 284 |
| G-O1 r1 | 2.294 | 871.8 | 5.765 | 84 |
| G-O1 r2 | 2.268 | 881.8 | 5.526 | 88 |
| G-O1 r3 | 2.273 | 879.9 | 5.458 | 88 |
| G-O3 r1 | 2.230 | 896.9 | 5.472 | 88 |
| G-O3 r2 | 2.235 | 894.9 | 5.524 | 88 |
| G-O3 r3 | 2.245 | 890.9 | 5.495 | 88 |

The -O3 Verilator build is slightly slower than -O1 (code size/I-cache); this
is reproducible across the 3 runs.

### Active phase vs full window

MicroBench prints PASS before the 520,000-cycle checkpoint; the remaining
~1.48 M cycles are the program spinning after the test. Both sides report a
checkpoint at 520,000 cycles:

| config | 520 k cycles s | kc/s | 2 M cycles s | full/active |
|---|---:|---:|---:|---:|
| Verilator -O3 | 4.619 | 112.6 | 17.621 | 3.82x |
| GSIM -O3 | 0.808 | 643.6 | 2.235 | 2.77x |

Verilator's throughput is essentially flat, while GSIM is ~640 kc/s during
the real workload and ~1.0 Mc/s in the idle tail. Consequently the 2 M window
ratio (7.88x) overstates GSIM's advantage during actual work; the active-phase
ratio is 5.72x. Any EIR comparison on this design should report both.

## Functional equivalence

All 12 timed runs exited 0 with no assertion or hang and reported
`cycles 2000000 ... 100.00%`. `load program size: 0x6de8` (28,136 B) on both.

* `MicroBench PASS` and all ten per-test `* Passed.` lines appear on both sides.
* Both simulators print the design `$write` text on stderr, interleaved with
  the harness progress lines. Removing the progress lines yields 486 bytes of
  design output with sha256
  `59eafdabacf3b3f8802eb6d88b73a59de45dac52983b477f9d2815931844a8d4`
  on both sides (identical).
* `io_success` is useless for this design: the generated RTL contains
  `assign io_success = 1'h0;` (`TestHarness-rocket.sv:88645`). A patched
  harness confirmed it stays 0 for all 2 M cycles on both sides.
* Final memory contents match. A check harness (a copy of `emu.cpp`, not the
  timed binary) hashed all 32 Mi words / 256 MiB of
  `mem$srams$mem` after cycle 2,000,000:

  ```
  [check] mem_hash=6b13ad04cab28da5 at cycle 2000000
  ```

  identical for Verilator and GSIM. This is the bit-exact gate used for EIR
  below; it does not depend on `$write` support.

## EIR

(filled in below)

## Reproduction

`bench/p21_baseline.sh` runs the whole matrix (builds plus 3 timed runs each)
with `TIME=`, the cycle defines, both locks and `-j2`. The check-harness patch
is in `bench/p21_check_harness.py`; it appends the `io_success` transition
print and the 256 MiB memory hash to a copy of `emu.cpp`.

Artifacts and full logs are in `/home/abc/p21-work/` (`veri`, `veri-o3`,
`gsim`, `gsim-o3`, `check`, `logs`).
