# Synthetic independent-bank MT scaling

Design: 32 banks x 1024 clocked combinational levels, 40960 primitive ops/cycle, groups capped at 192 ops on bank boundaries, contiguous owner maps. The only state is one 32-bit register per bank; banks share only the clock/reset ports and neither is read by the logic.

Host available memory at start: 19 GB. Build cores 3,4,5 under `build.lock`; timed on the per-T core sets under `bench.lock`. 3 interleaved rounds, median wall. `clang++`.

| T | cores | median wall (s) | min | max | speedup vs T=1 | user (s) | RSS (MB) | .text (KB) | cross fields | slice ops | checksum | stream |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 3 | 0.7637 | 0.7610 | 0.7715 | 1.00x | 0.760 | 99.2 | 248.8 | 0 | [] | 000000000f9e4800 | 869527b47deb2583 |
| 2 | 3,4 | 0.4417 | 0.4358 | 0.4418 | 1.73x | 0.872 | 99.2 | 256.2 | 0 | [20480, 20480] | 000000000f9e4800 | 869527b47deb2583 |
| 4 | 3,4,5,8 | 0.2703 | 0.2700 | 0.2708 | 2.83x | 1.070 | 99.2 | 258.3 | 0 | [10240, 10240, 10240, 10240] | 000000000f9e4800 | 869527b47deb2583 |
| 8 | 3,4,5,8,9,10,11,12 | 0.2426 | 0.2418 | 0.2469 | 3.15x | 1.924 | 99.2 | 258.4 | 0 | [5120, 5120, 5120, 5120, 5120, 5120, 5120, 5120] | 000000000f9e4800 | 869527b47deb2583 |

`checksum` XORs every output every 64 cycles; `stream` is FNV-1a
over every output on every cycle.  Both, and `final`, must be
identical for all T; a mismatch aborts the runner before this table
is written.

