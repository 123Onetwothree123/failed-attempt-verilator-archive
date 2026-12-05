# N1 status -- IR census, folding, CSE, DCE, alias

Branch: `n1-reduce`. Worktree: `/home/abc/gsim-sv-proto-n1`.
State: **in progress** -- census committed; passes under construction.

## Census of `out/stage0.ir.json` (137,836 ops)

Command:

```sh
python3 -m gen.opt.census --ir out/stage0.ir.json --groups \
    --json-out out/n1/census.json
```

| metric | value |
|---|---:|
| ops / consts / data ops | 137,836 / 614 / 137,222 |
| vars (wire/reg/input/output/mem) | 24,063 (21,329 / 2,707 / 10 / 11 / 6) |
| edges / ops with fanout > 1 | 253,169 / 15,915 |
| max fanout | 8,355 |
| pure multi-use values | 12,760 |
| M (materialized nodes) | 15,510 |
| dead pure ops / dead-by-cone | 7 / 9 |
| exact duplicate expression instances | 11,747 |
| unique expressions | 120,042 |
| wide ops (>64) / very wide (>128) | 478 / 185 |
| width <=1 / 2..8 / 9..32 / 33..64 / 65..128 / >128 | 71,526 / 49,776 / 6,744 / 9,312 / 293 / 185 |
| groups / avg / max / cross-group edges | 4,698 / 29.21 / 35 / 67,650 |

Top ops: mux 36,569, slice 30,799, eq 18,817, zext 12,520, and 8,880,
add 8,426, or 5,239, not 4,628, var 2,713, reg_next 2,707, redand 1,490,
redor 1,325, concat 1,250.

### Where the ops are

- 21,329 wire vars have a driver op; the op stream is mostly small RTL cones
  with only 15,915 multi-use values (12,760 pure). Almost nothing is dead:
  DCE alone removes 7-9 ops.
- Duplicate expression instances by op: slice 5,907, eq 2,488, not 1,481,
  redor 581, mux 356, redand 320, and 284, or 99, lt 80, ge 75, ...
  CSE is the largest single reduction lever.
- Pattern census: 14,415 slice(mux), 10,436 slice(not), 11,933 zext(slice),
  18,313 eq(const), 19,970 mux(const branch), 1,418 slice(slice),
  647 slice(concat), 8,112 mux(const,const), 2,348 eq(slice,const).
- All-const-argument pure ops: only 38 (ne 1, redand 34, redor 1, zext 2), so
  pure constant folding alone is tiny; constant-propagation through slice /
  mux / identity rules is where the constant wins are.
- Alias candidates (exact structural bit copies) before simplification: 0.
  Alias only becomes useful after slice/zext/mux rewrites create copies.

### What is removable

1. CSE: 11,747 duplicate instances (upper bound before dst/top-output
   constraints; no duplicate group touches a top output today).
2. Slice/zext/mux rewrites: slice(slice) 1,418, slice(concat) 647,
   zext(slice) 11,933 (slice of zext after rewriting), slice(not) 10,436
   (bit-level, N2's domain), mux(const) 19,970, mux(const,const) 8,112.
3. DCE after the above removes the ops that become unused.
4. The remaining mass (mux 36,569, eq 18,817) is real RTL; F reduction there
   needs N2 patterns and bit-level narrowing.

## Pass table

| pass | F | M | edges | duplicates | dead | wide |
|---|---:|---:|---:|---:|---:|---:|
| start | 137,836 | 15,510 | 253,169 | 11,747 | 7 | 478 |
| (filled as passes land) | | | | | | |

## Commands

```sh
python3 -m gen.opt.census --ir out/stage0.ir.json --groups \
    --json-out out/n1/census.json
python3 -m gen.opt.run_opt --ir out/stage0.ir.json \
    --out out/opt/npc.ir.json --passes fold,simplify,cse,alias,dce
python3 ir/validate.py out/opt/npc.ir.json
python3 tests/run_all.py
python3 tests/diff/run_diff.py --no-g1-g2
```

## Blockers / next step

None. Next: implement fold/simplify/cse/alias/dce, then the per-pass table
and the interpreter differential on the NPC IR.
