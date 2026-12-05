# G4 status -- semantics / correctness

Branch: `g4-semantics` (worktree `/home/abc/gsim-sv-proto-g4`)
Base: `788757f` (Stage 0 spike: program, IR schema, simple fixture)
Date: 2026-12-05

## 1. State

Complete for the Stage 0 synthetic deliverable. The NPC checker contract and
script are in place but have not been run end-to-end against G3's runner or a
G2 prototype yet, because neither exists on this branch.

| Deliverable | State |
|---|---|
| `docs/SUBSET.md` | done |
| `tests/sv/` eight cases | done |
| `tests/diff/` Verilator-vs-IR harness | done, fixture-only mode passes |
| `docs/CORRECTNESS.md` | done, updated for post-edge sampling and NPC UART streams |
| `tests/diff/check_npc.py` | done, self-test passes |
| `STATUS.md` | this file |

## 2. Commands run and results

All Verilator builds used `-j2` under
`flock /home/abc/gsim-probe/build.lock`. `free -g` showed 15 GB available
before the runs; disk had about 799 GB free on `/home`.

```
python3 tests/diff/run_diff.py --no-g1-g2
PASS arith_signed   cycles=30 outputs=7
PASS blocking_nba   cycles=32 outputs=4
PASS concat_slice   cycles=28 outputs=5
PASS dormant_branch cycles=33 outputs=2
PASS if_case        cycles=32 outputs=2
PASS mem_rw         cycles=32 outputs=2
PASS pipeline       cycles=34 outputs=3
PASS reset_mux      cycles=31 outputs=3
PASSED 8/8 cases

python3 tests/diff/selftest.py
DETECTED case=arith_signed   mutation=signed-lt-to-unsigned
DETECTED case=blocking_nba   mutation=nba-new-value
DETECTED case=concat_slice   mutation=slice-lsb-offset
DETECTED case=dormant_branch mutation=dormant-mul-to-and
DETECTED case=if_case        mutation=gt-to-lt
DETECTED case=pipeline       mutation=pipeline-new-p0
DETECTED case=reset_mux      mutation=reset-ignored
DETECTED case=mem_rw         mutation=pre-edge-sampling
SELFTEST PASSED 8 mutations detected

python3 tests/diff/check_npc.py --self-test
NPC checker self-test PASSED
```

`make_fixtures.py` regenerates every checked-in fixture deterministically.
Verilator lint of all eight SV cases is clean after widening the
`concat_slice` index to 3 bits.

## 3. Coverage map

| SV case | Construct under test | Wrong behaviour it catches |
|---|---|---|
| `blocking_nba.sv` | blocking temp + NBA old-value in one `always_ff` | `r` reads new `q` instead of old `q` |
| `reset_mux.sv` | synchronous reset with nonzero reset values, release and re-assert | reset ignored, or reset value lost |
| `if_case.sv` | `if/else if/else`, `case`, `casez` with `?` | priority or wildcard lowering error |
| `arith_signed.sv` | signed/unsigned compare, signed div/mod, `<<`, `>>`, `>>>` | unsigned compare on signed operands, wrong shift kind, truncation direction |
| `concat_slice.sv` | concat, replicate, dynamic `+:` select, lvalue part-select, NBA on parts | slice offset, truncation, or old-value part-select error |
| `mem_rw.sv` | synchronous write, combinational read, same-address read/write | write-through read, or pre/post memory boundary error |
| `pipeline.sv` | three-stage pipeline, held inputs | stale registers or a missing post-edge settle |
| `dormant_branch.sv` | rarely-taken `mode` branch driving both comb and state | gating that misses a reactivation |

## 4. Semantic corrections applied

The lead corrected two points; both are implemented and documented.

1. **Post-edge sampling.** `step()` is now pre-edge settle, commit (NBA and
   memory writes), then post-edge settle. Every output is sampled after
   `step()` and after the Verilator `clock = 1; eval()`. The old mixed
   pre-edge-combinational / post-edge-register boundary is gone. This changes
   `tests/sv/mem_rw.sv`: a combinational read in a write cycle now observes the
   new contents, while a register that samples that read still observes the old
   contents. The mutation self-test includes a `pre-edge-sampling` model and
   confirms `mem_rw` fails under it.
2. **NPC UART stream.** In the Verilator NPC run the RTL `$fwrite` UART bytes
   are on stderr and the trap/stats line is on stdout (BAD TRAP is written to
   stderr by the non-GSIM path). The GSIM harness keeps UART and trap on
   stdout. `check_npc.py` searches both streams for the trap line and
   auto-selects the UART stream, with `--verilator-uart-stream`,
   `--proto-uart-stream`, and raw `--*-uart` overrides.

## 5. G1 / G2 review notes

No G1 or G2 code exists on this branch or on the sibling worktrees at the time
of writing: all G1/G2/G3 worktrees are still at `788757f`. There are therefore
no extracted/generated bugs to report yet, and no G1/G2 failing test names.

Contract findings that G1/G2 must honour when they land:

| ID | Severity | Finding |
|---|---|---|
| S1 | high | `docs/IR.md` in the lead repo still describes commit-at-end without the post-edge settle. The corrected `step()` contract is in `docs/SUBSET.md` section 3.2 and `docs/CORRECTNESS.md` section 1.2. G2 must implement the second settle; otherwise every combinational output lags one cycle and `mem_rw` fails. |
| S2 | high | G1 must lower multiple blocking assignments in one `always_comb` to an SSA chain (last write wins). `if_case.sv` is the guard; a first-write-wins or dropped-assignment lowering will fail. |
| S3 | high | G1 must insert explicit `sext`/`zext` before mixed-width `eq/lt/...`; IR comparison ops compare the raw op values and do not extend implicitly. `arith_signed.sv` guards signed compare. |
| S4 | medium | G1 must model NBA lvalue part-selects as a single combined `reg_next` expression that reads the old register (`concat_slice.sv`), not as read-modify-write state. |
| S5 | medium | G1 must emit `unsupported` with a reason for every item in `docs/SUBSET.md` section 5. Silent drops are the main risk. |
| S6 | medium | G2 must apply `mem_write` only at commit and keep `mem_read` pre-edge for the register sample, then re-read post-edge for combinational outputs (`mem_rw.sv`). |
| S7 | low | The IR `shl`/`shr`/`sar` amount width and signedness are taken from the argument op; G1 should not rely on the host to mask a wider shift amount. |

## 6. Failing tests

None. All eight fixture-only cases pass, and all eight mutation checks are
detected. The NPC checker has only been exercised with its internal synthetic
records, not with a live baseline/prototype pair.

## 7. Blockers and next steps

- **Blocker:** G1, G2, and G3 are not available yet, so default
  `run_diff.py` mode and a live `check_npc.py` run cannot be executed.
- **Next:** set `G4_G1_CMD` and `G4_G2_CMD` to the integrated extractor and
  generator commands, run `python3 tests/diff/run_diff.py`, then run
  `check_npc.py` on `microbench-riscv64gc-npc.bin` once G3's runner exists.
- **Lead action:** update the lead `docs/IR.md` step contract to the post-edge
  settle so G2 and the fixtures share one normative description.
- No merge, no PR, no edits to other worktrees. Branch is pushed as backup only.
