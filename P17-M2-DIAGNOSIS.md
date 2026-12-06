# P17 M2 diagnosis: the frontend never fires

Goal: find why the EIR model of XiangShan mini-chisel6 retires zero
instructions (`rob.instrCntReg == 0`, UART 0 B) while 400-560 registers change
per cycle and the DRAM image is byte-identical to the reference.

Method: a read-only probe API in the generated model (`--probe-var NAME`,
`GsimModel::probe(i)`), plus gdb reads of arbitrary class-0 registers using
the `reg0_` base and the codegen's reg-slot order. No behaviour changes; the
NPC release model hash is still `da14bec0...`.

## Evidence

Probe output, cycles 50-130 (reset deasserts after cycle 50):

| signal | value |
|---|---|
| `l_soc.reset_sync_resetSync.pipe_reset` | 3 -> 2 -> 0 (reset released) |
| `rob.instrCntReg` | 0 |
| `rob.commitInstrCounter` | 0 |
| `ctrlBlock.data_cf_pc` | 0 |
| `ifu.f1_ftq_req_startAddr` | 0 |
| `ifu.f1_ftq_req_nextStartAddr` | 0 |
| `ifu.f2_half_snpc_0` | 0 |
| `ftq.entry_fetch_status_0` | 1 |
| `icache.missUnit.entries_0.state` | 0 |
| `icache.missUnit.entries_0.respDataReg_0` | 0 |
| `icache.mainPipe.missSlot_valid` | 0 |
| `memory.ram._rdata_mem_read_data_0/1` | 0 |
| `memory.ram.rdata_mem._GEN_0` | 0x70000000 |

`_GEN_0 = ((araddr - 0x80000000) >> 5) << 2`; 0x70000000 corresponds exactly
to `araddr = 0`. So the only memory request the model makes is for address 0.

gdb reads of additional class-0 registers:

| signal | value |
|---|---|
| `bpu.io_reset_vector` | 0x10000000 (the RTL reset vector) |
| `ftb.REG` | 1 |
| `ftb.REG_1` | 0 -> 1 at cycle 54 |
| `ftb.s1_pc_dup_0` | 0x10000000 from cycle 54 |
| `ftb.s2_pc_dup_0` | 0 |
| `ftq.ifuPtr / bpuPtr / commPtr` | 0 / 0 / 0 |
| `ftq.entry_is_to_send_*` | 0 |
| `ctrlBlock.frontendFlushValid` | 0 |
| `ctrlBlock.s1_redirect_valid_reg` | 0 |
| `ftq.backendRedirectReg_bits_cfiUpdate_pc` | 0 |
| `ifu.f0_fire`, `ifu.f1_fire` | 0 at cycles 50-100 |
| `ftb.io_s0_fire_1`, `ftb.io_s1_fire_1` | 0 at cycles 50-100 |
| `ftq.bpu_in_fire` | 0 at cycles 50-100 |

## Reading

- Reset is released and the design does clock: `pipe_reset` walks 3->2->0 and
  the model commits 400-560 register changes every cycle.
- The reset vector is present and reaches the BPU/FTB: `io_reset_vector =
  0x10000000`, and `ftb.s1_pc_dup_0` is loaded with 0x10000000.
- But the frontend pipeline never advances: every `*_fire` is 0, the BPU
  s2/s3 PCs stay 0, the FTQ pointers are all 0, and the IFU never issues a
  fetch. There is no instruction in flight, so nothing can retire; the UART
  and the DRAM store path are never reached.
- The first (and only) memory request is address 0, i.e. the FTQ's
  zero-initialized `ftq_pc_mem` entry, not the reset vector.

This rules out the reset polarity/timing, the DRAM preload, the memory
read/write path and the execution units as the first failure. The failure is
the frontend start-up handshake: the mechanism that turns the loaded predictor
PC into the first FTQ/IFU request never triggers in EIR.

## Strongest hypothesis

The EIR model loses one control dependency in the FTQ/BPU bootstrap. Candidate
mechanisms, in order:

1. A next-state or activation edge in the FTQ/BPU handshake is dropped because
   the extractor maps each register to a single always block (`dly_block`) and
   the reset/redirect assignment of one of the bootstrap registers lives in a
   different block than its data assignment.
2. One of the two tolerated frontend constructs (`async-reset` in SoCMisc does
   not affect the core; the `negedge` clock gate is unused) is not the cause,
   so this is an extraction/codegen semantic issue, not a known-unsupported
   construct.
3. The bootstrap depends on a combinational loop broken by the EIR
   single-pass settle, so a fire that should assert in the same cycle only
   appears a cycle later and is missed by a one-shot.

The exact signal was not identified within the time box: doing so needs the
same 14 signals from the Verilator reference (a `--public` rebuild) at cycles
0-100, which was outside the two-codegen/compile budget.

## Reproduction

```sh
# probe build (uses the model in out/model-probe)
bench/xs_pipeline.sh extract eir group codegen build
# then run with --probe-cycles N (the probe model prints P <cycle> <i> <name> <value>)
out/model-probe/xs designs/xs-tests/cmark/program.bin 130 --probe-cycles 130
```

The probe list is in `/tmp/opencode/p17_probes_ok.txt` (14 names) and the gdb
scripts are in `/tmp/opencode/p17_*.gdb`; they only read model state.
