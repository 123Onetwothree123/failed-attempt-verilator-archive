# Differential correctness contract

Status: frozen for the Stage 0 spike. Owner: G4.

This document is the contract behind `tests/diff/run_diff.py` and
`tests/diff/check_npc.py`. It says exactly what is compared, at which cycle
boundary, and what is intentionally ignored.

## 1. Synthetic SV differential contract

For each case under `tests/sv/` there is a metadata file under
`tests/diff/cases/` and an IR fixture under `tests/diff/fixtures/`.

### 1.1 Inputs

- The metadata lists the top-level input names excluding `clock`.
- The harness builds one deterministic trace: `reset_cycles` rows with
  `reset = 1` and every other input 0, followed by the listed `vectors` with
  `reset = 0` unless a vector overrides it.
- The identical trace file is fed to the Verilator testbench and to the IR
  interpreter. No random source is used at run time.
- Every non-clock input is driven every cycle. Undriven inputs would be a test
  bug, not a feature.

### 1.2 Cycle boundary

The IR `step()` contract is post-edge: settle combinational logic with the
current register state and inputs, commit nonblocking state, then settle
combinational logic again so every value reflects the committed state. The
Verilator testbench reproduces exactly that boundary:

1. Apply the cycle's inputs with the clock low.
2. Drive `clock = 0`, `eval()` (pre-edge settle).
3. Drive `clock = 1`, `eval()` (posedge, NBA commit, post-edge settle).
4. Sample **every** output after the post-edge settle. This is
   `f(register_state_after_commit, inputs)` for combinational outputs and
   `register_state_after_commit` for register outputs.
5. Print one line: `cycle name=value name=value ...` with names sorted
   lexicographically.

The Python IR interpreter performs the same pre-edge settle, commit, and
post-edge settle, and reads every output after `step()` returns. There is no
mixed pre/post sampling: all compared outputs are post-edge on both sides.

### 1.3 Outputs compared

- The metadata `compare` list names the top-level outputs in scope.
- Every listed output is compared every cycle.
- Values are printed in decimal in the range of the port width.
- The first mismatch is reported as:
  `MISMATCH case=<case> cycle=<n> signal=<name> expected=<verilator> actual=<ir>`
  followed by the full expected/actual lines for that cycle.
- A missing or extra output line, a non-numeric value, or a differing cycle
  count is also a failure.

### 1.4 `--no-g1-g2` mode

`python3 tests/diff/run_diff.py --no-g1-g2` compiles each SV case with
Verilator and compares it against the checked-in IR fixture executed by the
reference interpreter. This mode is the self-check of the harness and of the
IR fixtures; it does not need G1 or G2.

Default mode (without the flag) is reserved for the integrated path. It reads
`G4_G1_CMD` and `G4_G2_CMD`:

- `G4_G1_CMD` is a shell template with `{sv}` and `{ir}` substitutions. It must
  produce the IR JSON at `{ir}`.
- `G4_G2_CMD` is a shell template with `{ir}`, `{model}` substitutions. It must
  produce an executable at `{model}`. The executable takes the trace file as
  `argv[1]` and writes comparison lines in the format above.

If either variable is unset, default mode exits with a clear message and tells
the operator to pass `--no-g1-g2`. The harness never silently substitutes the
fixture for a missing G1/G2.

### 1.5 Reproducibility and resources

- Work roots live under `<repo>/build/diff/<case>` and are removed before each
  build unless `--keep` is passed.
- Verilator builds run under `flock /home/abc/gsim-probe/build.lock` with
  `-j2`.
- Available memory is checked with `free -g` before any build; the harness
  stops if available memory is below 6 GB.
- The harness is deterministic: same SV, same fixture, same trace, same output.

## 2. NPC checker contract

`tests/diff/check_npc.py` compares a Verilator baseline run and a prototype run
on the same image. The runner belongs to G3; this script only consumes its
output.

### 2.1 Inputs and streams

The checker accepts either:

- `--verilator-log FILE` and `--proto-log FILE` for already captured logs, or
- `--verilator-cmd CMD` and `--proto-cmd CMD` with `--image FILE`, in which
  case each command is executed with the image path appended and its stdout and
  stderr captured separately.

Program UART and harness status use different streams:

- **Verilator baseline:** the RTL `$fwrite` UART bytes go to **stderr** (the
  program writes file descriptor 2); the GOOD TRAP / BAD TRAP line and the
  statistics block go to **stdout** (BAD TRAP is written to stderr in the
  non-GSIM path, so the checker searches both streams for the trap line).
- **GSIM prototype:** UART bytes and the trap line both go to **stdout**.

The checker auto-detects the UART stream: if the stdout prefix before the trap
line contains non-control bytes it is treated as UART (prototype style);
otherwise stderr is used (Verilator style). `--verilator-uart-stream` and
`--proto-uart-stream` (`stdout`, `stderr`, or `auto`) override the choice.
`--verilator-uart FILE` / `--proto-uart FILE` supply raw UART bytes directly
and take precedence over stream parsing.

Control lines (`收到仿真 halt 请求`, `[heartbeat]`, `[pc-sample]`, and a trap
line) are stripped from stream-derived UART. A runner that emits other text on
the UART stream must use `--*-uart` files or a separate stdout/stderr file.

### 2.2 Fields compared

The trap line is matched with:

```
HIT (GOOD|BAD) TRAP at pc = 0x<hex>[, code = <dec>], cycles = <dec>
```

Optional trailing text (`instructions = ...`, `ipc = ...`) is ignored.

| Field | Rule |
|---|---|
| outcome | GOOD vs BAD must match |
| halt PC | integer value of the PC field must match |
| halt code | 0 for GOOD; the decimal code for BAD must match |
| UART bytes | exact byte sequence on the UART stream must match |
| UART checksum | FNV-1a 64 below must match (implied by bytes, reported for logs) |
| cycles | must match exactly unless `--ignore-cycles` is given |

For a trap line found on stdout, the UART bytes are the selected stream before
the trap line. For a trap line found only on stderr (BAD trap in the Verilator
path), the UART bytes are the selected stream before the trap line; when the
selected stream is stdout, all of stdout before any control-line stripping is
used. The exact byte stream is authoritative.

### 2.3 UART checksum definition

FNV-1a, 64-bit, over the raw UART bytes in order:

```
h = 0xcbf29ce484222325
for b in uart_bytes:
    h = ((h ^ b) * 0x100000001b3) & 0xffffffffffffffff
```

The checksum is written as 16 lowercase hex digits. It is a compact identity
for the UART payload; the exact byte comparison is still authoritative.

### 2.4 First mismatch reporting

The checker reports the first failing field in this order: outcome, halt PC,
halt code, UART length, first differing UART byte (offset, expected, actual),
UART checksum, cycles. It prints both parsed records and both checksums so a
log can be filed without re-running.

Exit status is 0 on full match, 1 on mismatch, 2 on usage or parse error.

## 3. Intentionally not compared

- Wall-clock time, host performance, IPC, instructions/sec.
- Perf-counter blocks and any line after the trap line.
- Log prefixes, ANSI colour, whitespace around the trap line.
- `instructions = ...` and `ipc = ...` trailing fields.
- Trace/VCD content; the spike does not produce trace.
- Cycle counts when `--ignore-cycles` is explicitly requested (used only to
  isolate a known scheduling offset, never for a pass).
- The order in which UART bytes are flushed to the terminal; only the byte
  stream order matters.

## 4. Failure policy

A failing differential case is never weakened or skipped to make a run green.
The case stays in `tests/sv/`, the failure is recorded in `STATUS.md` with the
cycle, signal, expected and actual values, and the responsible workstream
(G1 extraction or G2 execution) is named. The lead may waive a case only by an
explicit note in `STATUS.md`; the code and fixture remain.
