# E2 status: EIR codegen

Updated: 2026-12-05. Branch `e2-codegen`, worktree
`/home/abc/gsim-sv-proto-s2e2`.

## State

- Frozen contract copied: `docs/EIR.md`, `docs/STAGE2-PROGRAM.md`.
- `gen/eir/codegen.py` emits a self-contained `model.h`/`model.cpp` with the
  Stage 1 `GsimModel` ABI and `gsim_port_*` helpers.
- Settle is a small number of large range functions (`settle_cN`) with every
  group body inline (GSIM `subStep` style), not one function per group.
- 8-bit coarse active words, initialized per-word with the exact valid bit
  mask (no `fill(0xFF)` over 64-bit words).
- Per-value width classes: `uint64_t` (<=64), `unsigned __int128` (<=128),
  `GsimWideT<lanes>` (>128, lanes = ceil(width/64)).
- Group bodies evaluate nodes in id order then sinks in array order; field
  updates compare and activate direct-consumer groups; group-local nodes use
  declared locals.
- Registers compute into persistent next buffers; commit applies every reg in
  reg-node order (reference behavior). `--dirty-regs` is present for the
  later, separately validated experiment.
- Profile counters count primitive ops in evaluated (post-fusion) trees plus
  groups checked/active.
- Both lead-review fixes are in: `input_readers` keyed by input var id, and
  local declarations emitted for every non-inlined non-field comb/mem_read
  node in a group.

## Validation

- Hand-written fixture `tests/eir_codegen/fixtures/min.eir.json` covers input
  nodes, a reg, comb add/mux, mem_read, mem_write and an fwrite sink.
- `tests/eir_codegen/run_tests.py` compiles the fixture model and compares the
  trace and side-effect bytes against an independent EIR reference
  interpreter. PASS for cap 1/2/3/4/8 and `--no-inline`, 40 cycles.

## First NPC build

EIR: `/home/abc/gsim-sv-proto-s2e1/out/eir/npc.eir.json`
(`M=9324`, `M_comb=6601`, `M_state=2717`, `R=2707`, `M_sink=6`, `F=126536`).

```sh
python3 -m gen.eir.codegen --eir /home/abc/gsim-sv-proto-s2e1/out/eir/npc.eir.json \
    --groups auto --cap 35 --out out/eir/model --profile
timeout 300 flock -w 300 /home/abc/gsim-probe/build.lock \
    g++ -O3 -std=c++17 -DGSIM_PROFILE -I out/eir/model \
    out/eir/model/model.cpp bench/npc_main.cpp -o out/eir/npc
```

- Codegen 0.7 s; compile 111 s wall.
- Groups 267 (fallback contiguous, cap 35), active words 34, C 46484.
- `n_fields=5487`, `n_inlined=7` (E1 already fused most single-use cones).
- model.cpp 8.68 MB (48,121 lines).
- `.text` 1,259,653 B.

## Next

1. Run the 200k UART prefix against the golden prefix; require nonzero bytes
   and byte-identical output.
2. Consume E1 fixture EIRs as they appear and run them against the interp
   oracle.
3. Full NPC run; record A/C/G, wall, checksum, halt PC and UART sha.
4. Re-check codegen assembly for mux/cmov and wide helper overhead after the
   first correct boot.
