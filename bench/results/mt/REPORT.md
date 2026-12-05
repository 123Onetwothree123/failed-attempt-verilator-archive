# M1 measurement tables

## Settle phases (full image)

| phase | calls | groups/call | ops/call | ops share | leftover |
|---|---:|---:|---:|---:|---:|
| pre | 1514230 | 0.00 | 0.8 | 0.0033% | 0 |
| post | 1514230 | 103.40 | 25017.7 | 99.9967% | 0 |

## DAG

- groups 518, levels 90, max level width 24, components 1
- value edges 3105, max fanout 159 (group 135), max fanin 26 (group 45)
- static chain 90 groups / 23565 ops
- waves: none=90, t2_640=216, t4_1280=115, t4_4000=90, t8_2560=92

## Partitions

| key | passes (1/2/3/4/5) | cross/phase | work ops | ideal | imb | barriers/cyc | wall s | speedup |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| active_bal_t2:defer | 6/19994/0/0/0 | 78 | 22791 | 14736 | 1.12 | 3.00 | 6.11 | 1.00 |
| active_bal_t2:optimistic | 1321/18679/0/0/0 | 78 | 19667 | 14736 | 1.24 | 2.93 | 5.42 | 1.13 |
| active_bal_t2:pull | 6/19994/0/0/0 | 78 | 22912 | 14736 | 1.24 | 3.00 | 6.14 | 1.00 |
| active_bal_t4:defer | 6/10014/9980/0/0 | 101 | 17260 | 10538 | 1.74 | 3.50 | 5.62 | 1.09 |
| active_bal_t4:optimistic | 2686/8097/9217/0/0 | 101 | 15033 | 10538 | 1.71 | 3.33 | 5.07 | 1.20 |
| active_bal_t4:pull | 6/657/16942/2395/0 | 101 | 18361 | 10538 | 1.72 | 4.09 | 6.05 | 1.01 |
| active_bal_t8:defer | 6/6754/8121/4264/855 | 157 | 12315 | 6738 | 2.31 | 3.96 | 5.89 | 1.04 |
| active_bal_t8:optimistic | 1146/6683/9078/3025/68 | 157 | 10503 | 6738 | 2.30 | 3.71 | 5.34 | 1.15 |
| active_bal_t8:pull | 6/27/2225/13280/2165 | 157 | 13438 | 6738 | 2.33 | 5.23 | 6.94 | 0.88 |
| group_count_t2:defer | 6/19994/0/0/0 | 68 | 22791 | 14426 | 1.13 | 3.00 | 6.11 | 1.00 |
| group_count_t2:optimistic | 1321/18679/0/0/0 | 68 | 19667 | 14426 | 1.25 | 2.93 | 5.42 | 1.13 |
| group_count_t2:pull | 6/19994/0/0/0 | 68 | 22912 | 14426 | 1.25 | 3.00 | 6.14 | 1.00 |
| group_count_t4:defer | 6/15171/48/4775/0 | 85 | 20789 | 11167 | 2.01 | 3.48 | 6.38 | 0.96 |
| group_count_t4:optimistic | 1316/13861/551/4272/0 | 85 | 17732 | 11167 | 2.24 | 3.39 | 5.68 | 1.08 |
| group_count_t4:pull | 6/15171/48/4775/0 | 85 | 21126 | 11167 | 2.25 | 3.48 | 6.45 | 0.95 |
| group_count_t8:defer | 6/8772/6447/1431/3320 | 122 | 14855 | 7141 | 2.54 | 3.97 | 6.45 | 0.95 |
| group_count_t8:optimistic | 1142/9065/5431/3205/1157 | 122 | 12451 | 7141 | 2.90 | 3.71 | 5.76 | 1.06 |
| group_count_t8:pull | 6/27/13228/2273/1693 | 122 | 16557 | 7141 | 2.93 | 4.75 | 7.32 | 0.83 |
| static_ops_t2:defer | 6/19994/0/0/0 | 69 | 22791 | 14450 | 1.13 | 3.00 | 6.11 | 1.00 |
| static_ops_t2:optimistic | 1321/18679/0/0/0 | 69 | 19667 | 14450 | 1.25 | 2.93 | 5.42 | 1.13 |
| static_ops_t2:pull | 6/19994/0/0/0 | 69 | 22912 | 14450 | 1.25 | 3.00 | 6.14 | 1.00 |
| static_ops_t4:defer | 6/15185/108/4701/0 | 129 | 20444 | 10993 | 2.00 | 3.48 | 6.30 | 0.97 |
| static_ops_t4:optimistic | 1321/13892/751/4036/0 | 129 | 17243 | 10993 | 2.23 | 3.38 | 5.57 | 1.10 |
| static_ops_t4:pull | 6/15185/71/4738/0 | 129 | 20976 | 10993 | 2.24 | 3.48 | 6.42 | 0.95 |
| static_ops_t8:defer | 6/8937/6347/3865/845 | 148 | 13813 | 6940 | 2.58 | 3.83 | 6.13 | 1.00 |
| static_ops_t8:optimistic | 1288/8838/5629/4130/115 | 148 | 11674 | 6940 | 2.93 | 3.65 | 5.55 | 1.10 |
| static_ops_t8:pull | 6/27/13248/2372/2053 | 148 | 15347 | 6940 | 2.96 | 4.67 | 7.00 | 0.87 |

## One-pass wavefront bound (gates)

| key | work ops/cycle | barriers/cyc | wall s | speedup |
|---|---:|---:|---:|---:|
| active_bal_t2:gates | 21393 | 2.00 | 5.66 | 1.08 |
| active_bal_t4:gates | 15850 | 2.00 | 4.81 | 1.27 |
| active_bal_t8:gates | 10481 | 2.00 | 4.24 | 1.44 |
| group_count_t2:gates | 20512 | 2.00 | 5.46 | 1.12 |
| group_count_t4:gates | 17400 | 2.00 | 5.15 | 1.19 |
| group_count_t8:gates | 10889 | 2.00 | 4.33 | 1.41 |
| static_ops_t2:gates | 20419 | 2.00 | 5.44 | 1.12 |
| static_ops_t4:gates | 17173 | 2.00 | 5.10 | 1.20 |
| static_ops_t8:gates | 10658 | 2.00 | 4.28 | 1.43 |

## Cross-slice fields (selected)

- static_ops_t4:optimistic: 2512 fields {'0': 2507, '1': 3, '16': 1, '3': 1}, 7499 reads
- active_bal_t4:optimistic: 1925 fields {'0': 1919, '1': 4, '16': 1, '3': 1}, 5673 reads
