# Differential harness

This directory owns the Stage 0 semantics checks for the GSIM-style SV
backend. It compares small SV modules against Verilator on a deterministic
input trace. The normative subset is `docs/SUBSET.md`; the comparison contract
is `docs/CORRECTNESS.md`.

## Layout

| Path | Meaning |
|---|---|
| `cases/*.json` | per-case metadata: SV file, reset length, compared outputs, trace vectors |
| `fixtures/*.ir.json` | checked-in gsim-sv-ir v1 fixtures for every SV case |
| `make_fixtures.py` | regenerates `fixtures/` |
| `irs.py` | reference IR interpreter (pre-edge settle, commit, post-edge settle) |
| `run_diff.py` | Verilator vs IR differential runner |
| `selftest.py` | mutates fixtures and proves the runner detects the bugs it guards |
| `check_npc.py` | Verilator-vs-prototype NPC checker (UART, halt PC, halt code, cycles) |

## Quick start

```sh
python3 tests/diff/run_diff.py --no-g1-g2
python3 tests/diff/selftest.py
python3 tests/diff/check_npc.py --self-test
```

`--no-g1-g2` is the fixture-only mode. It compiles each SV case with
Verilator and compares the checked-in IR fixture, so it works before G1 and G2
land. Without the flag the runner needs:

```sh
export G4_G1_CMD='<command with {sv} and {ir}>'
export G4_G2_CMD='<command with {ir}, {model}, {work}>'
python3 tests/diff/run_diff.py
```

The G2 executable must accept the trace file as `argv[1]` and print
`cycle name=value ...` lines with sorted names.

## NPC checker

The checker has no dependency on the runner implementation. It accepts either
captured logs or commands:

```sh
python3 tests/diff/check_npc.py \
  --verilator-cmd '<baseline command>' \
  --proto-cmd '<prototype command>' \
  --image <image.bin>
```

For the Verilator path, program UART is on stderr and the trap/stats line is on
stdout. For the prototype harness, UART and the trap line are on stdout. These
are the defaults; override with `--verilator-uart-stream` /
`--proto-uart-stream` (`stdout`, `stderr`, or `auto`), or pass raw bytes with
`--verilator-uart` / `--proto-uart`.

## Resource rules

Every Verilator build runs under `flock /home/abc/gsim-probe/build.lock` with
`-j2`. The harness checks `free -g` and stops below 6 GB available. Build
products live under `build/diff/<case>` and are removed unless `--keep`.
