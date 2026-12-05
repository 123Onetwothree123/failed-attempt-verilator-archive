# Synthetic independent-bank MT scaling

Design: 32 banks x 1536 clocked combinational levels, 61440 primitive ops/cycle, one group per bank, contiguous owner maps. The only state is one 32-bit register per bank; banks share only the clock/reset ports and neither is read by the logic.

Host available memory at start: 19 GB. Build cores 3,4,5 under `build.lock`; timed on the per-T core sets under `bench.lock`. 3 interleaved rounds, median wall. `clang++`.

| T | cores | median wall (s) | min | max | speedup vs T=1 | user (s) | RSS (MB) | .text (KB) | cross fields | slice ops | checksum | stream |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 3 | 1.1604 | 1.1588 | 1.1613 | 1.00x | 1.158 | 139.2 | 383.9 | 0 | [] | 0000000094bd1000 | 1b7998df373eeb83 |
| 2 | 3,4 | 0.6385 | 0.6345 | 0.6428 | 1.82x | 1.271 | 139.2 | 360.0 | 0 | [30720, 30720] | 0000000094bd1000 | 1b7998df373eeb83 |
| 4 | 3,4,5,8 | 0.3756 | 0.3729 | 0.3761 | 3.09x | 1.494 | 139.2 | 361.8 | 0 | [15360, 15360, 15360, 15360] | 0000000094bd1000 | 1b7998df373eeb83 |
| 8 | 3,4,5,8,9,10,11,12 | 0.2889 | 0.2865 | 0.2960 | 4.02x | 2.293 | 139.2 | 362.3 | 0 | [7680, 7680, 7680, 7680, 7680, 7680, 7680, 7680] | 0000000094bd1000 | 1b7998df373eeb83 |

`checksum` XORs every output every 64 cycles; `stream` is FNV-1a
over every output on every cycle.  Both, and `final`, must be
identical for all T; a mismatch aborts the runner before this table
is written.

