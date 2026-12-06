# P17 report: EIR on a second real design (XiangShan mini-chisel6)

Date: 2026-12-06. Branch `p17`, worktree `/home/abc/gsim-sv-proto-p17`, base
`origin/master` `3a1f501`. Details and the item ledger: `STATUS.md`.

## 0. Design and baseline

- **XiangShan mini-chisel6**, RTLMeter `designs/XiangShan` rev `8fae59b`:
  Chisel-generated `SimTop.v` (865,916 lines, 999 modules), `arrays.v`,
  `Difftest.v`, `constantin.v`, and the common JTAG/flash/SD helpers.
- Top `SimTop`, clock `clock`, active-high synchronous `reset`; UART is the
  top-level `difftest_uart_out_valid/ch` pair (the RTLMeter tb writes it with
  `$write`, skipping `0x0d`).
- cmark image `program.bin` (17,152 B), `+iterations=1` patched into DRAM word
  `0x200/8`, exactly as the RTLMeter tb does.
- Verilator baseline (RTLMeter, v5.054): 293,571 cycles, 83.6 s wall,
  `Hit Good Trap`, 404 UART bytes (418 `valid` cycles, first at cycle 4023).

## 1. M1 extraction

| metric | value |
|---|---|
| Verilog -> Verilator JSON | 10.7 s, peak RSS 1.56 GB, 424 MB JSON + 70 MB meta |
| vars | 221,732 |
| ops | 1,053,682 |
| regs / memories | 77,516 / 402 RTL (+ `__ext_ram`) |
| inputs / outputs | 8 / 4 |
| max width | 32,768 |
| extraction | 31.7 s, peak RSS 8.96 GB, IR JSON ~135 MB |
| raw unsupported | 1,893 reasons, of which 1,872 are DPI assert task calls |

The raw reasons before porting were 52 ops (0.005%): 26 Chisel `constantin`
DPI constants, the 4-lane DPI DRAM, flash/SD-card DPI helpers, SimJTAG
`TICK_DELAY`, 12 SRAM loop counters, one each of `async-reset`,
`dynamic-lvalue`, `negedge-clock`, `timing`, `fwrite-format`, partial lvalues
and `LOOP`. After the extensions below the remaining reasons are side-effect
only.

### Porting extensions (needed by a real design)

1. **DPI-C DRAM.** `MemRWHelper` implements the 8 GiB SoC memory as four
   `ram_read`/`ram_write` DPI lanes. `--ext-ram-depth` maps them to the
   synthetic 64-bit memory `__ext_ram`; `load_mem_raw`/`set_mem` preload the
   image and the iteration word; `mem_write` gained a byte/bit `mask`.
2. **DPI-C constants.** `initial value = x_constantin_read()`; `--dpi-const`
   substitutes the `constantin.cpp` table.
3. **Masked/partial SRAM writes.** Chisel writes SRAMs as
   `for (i=0;i<2;i++) if (wmask[i]) ram[addr][i*256 +: 256] <= wdata[...]`.
   Verilator keeps this as `LOOP` + `SEL(ARRAYSEL, dynamic lsb)`; G1 dropped
   the whole statement. **144 of 402 memories, including every I-cache,
   D-cache, L2 and L3 data/tag array, had reads and zero writes.** The
   extractor now unrolls constant-trip-count loops, resolves part-select
   lvalues and emits masked writes; EIR/codegen apply them with
   `gs_masked_store` in all element widths (up to 2,672 bits). After the fix
   all 402 memories have writes and there are 760 masked `mem_write` sinks.
4. Verilator `AstNode` name decoding for Chisel double-underscore modules
   (`SyncDataModuleTemplate__8entry`) -- without it extraction aborts.

`--tolerate-unsupported` is required to turn the remaining side-effect-only
constructs into 0 instead of aborting; every entry is listed in
`out/ir/xs.stats.json`.

## 2. EIR build

| metric | value |
|---|---|
| EIR | F = 1,090,571 tree ops, M = 165,706 nodes (87,059 comb, 77,524 state, 1,123 sinks) |
| g192 groups | 8,276 (cap 35 nodes / 192 ops), 310,066 cut edges, 1,027 active words |
| codegen | 10 s, RSS 1.4 GB, `model.cpp` 86.7 MB |
| model compile | clang 23 `-O1`, 9 m 45 s, 5.5 GB RSS, needs `-fbracket-depth=20000` and a 512 MiB stack |

The NPC release model is still byte-identical: the new emission paths
(`--ext-mem`, masks, `load_mem_raw`/`get_mem`, balanced wide concat) are
opt-in, `model.cpp` sha `da14bec0...` unchanged. G1 synthetic suite 11/11 and
EIR fixtures 13/13 still pass.

## 3. M2 correctness: FAILED, first mismatch at cycle 4023

Reference and EIR harness use the same contract (50 reset posedges, image and
iteration word preloaded, UART sampled on the posedge).

| run | cycles | UART bytes | uart valid cycles | first valid | wall | cycles/s | RSS |
|---|---:|---:|---:|---:|---:|---:|---:|
| Verilator full | 293,571 | 404 | 418 | 4023 | 83.6 s | 3,513 | 20 MB |
| EIR 200k prefix | 200,000 | **0** | **0** | **never** | 165 s | 1,212 | 1.07 GB |
| EIR full | 293,571 | **0** | **0** | **never** | 244.0 s | 1,203 | 1.07 GB |

- First observable mismatch: the reference asserts `difftest_uart_out_valid`
  for the first time at cycle 4023 (`Running CoreMark for 1 iterations`); the
  EIR model never asserts it in 293,571 cycles.
- The design is not frozen: the model commits 400-560 changed registers per
  cycle (`nd0_` at the commit entry), and a full run performs the same
  293,571 steps. It executes but never retires an instruction
  (`rob.instrCntReg` reads 0 at 1k and 20k cycles), so no store or print ever
  happens.
- The DRAM image is loaded correctly: after 4,000 cycles the EIR model's
  `__ext_ram` matches the reference's (`dram_nonzero=1797`, last nonzero word
  `0x75d`, both identically to the reference).
- The performance numbers above are **capacity, not a result**: a 2.9x
  Verilator slowdown is measured on a model that does not compute the right
  answer. They only bound the flow (1.07 GB RSS, 244 s full run, 10-minute
  compilation).

### Minimal reproducer for the one fixed structural gap

`tests/p17/loop_mem.sv` + `tests/p17/check_extract.py` is the exact Chisel
SRAM idiom (`for` + `if (wmask[i])` + `mem[addr][i*8 +: 8]`). Before the
change it produced **zero** `mem_write` ops (and a `LOOP`/partial-lvalue
reason); now it produces two masked writes. This reproduces the mechanism that
made all cache arrays read-only, and it is committed as a regression test.

### What is still different (candidates, not localized)

- 1,872 `STMTEXPR` task calls are dropped, all `xs_assert` DPI calls inside
  `ifndef SYNTHESIS` assertion blocks (side-effect only).
- One `async-reset` block (`SoCMisc` interrupt synchronizer), one
  `negedge-clock` (`STD_CLKGT_func`, outputs unused), and 12 undriven SRAM
  loop counters.
- The design relies on the AXI/L2/DRAM path for the first fetch. All its
  memories are now modeled, but the residual failure is a semantic mismatch,
  not a missing statement, and is not localized without internal state probes
  (the EIR model has no VCD/probe facility).

## 4. Conclusion

- **EIR is not NPC-specific at the front end.** A 1.05 M-op Chisel SoC with
  402 memories extracts, builds, groups and compiles; the raw unsupported
  count is 0.005% and every remaining item is a dropped side effect.
- **It is not yet a second working design.** The port exposed one real
  backend hole (masked/partial memory writes, now implemented and regression
  tested) but the model still does not retire a single instruction; M2 stops
  at the first-mismatch gate (cycle 4023, 0 vs 34 UART bytes at 200k).
- **Envelope:** the model is 86.7 MB of C++, 8,276 groups and 10 minutes of
  compile at `-O1`; `-O3`/LTO was not attempted because correctness fails.
  A 1 M-op design is within the stated op gate but at the practical edge of
  this code generator (no probe/trace facility, one huge TU, stack depth).

## 5. Artifacts

- `STATUS.md`, `P17-REPORT.md` (this file).
- `ir/extract.py` (G1 copy + the extensions above).
- `gen/ir.py`, `gen/eir/{build,schema,codegen}.py` (mask support,
  `--ext-mem`, `load_mem_raw`/`set_mem`/`get_mem`).
- `bench/xs_main.cpp` (EIR harness), `bench/xs_verilator_main.cpp`
  (Verilator harness, same contract), `bench/xs_pipeline.sh` (memguard, one
  case at a time).
- `designs/xs-tests/cmark/program.bin` (from RTLMeter), `tests/p17/`.
- Raw outputs under `out/` (gitignored): `ir/xs*.json`, `eir/xs*`,
  `model-xs6/`, `xs-full.uart`, `xs-ref-full.uart`, `vxs/`.
