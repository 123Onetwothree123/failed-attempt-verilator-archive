| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 25.320 | 12.727/25.432 | 12.660 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 5.757 | 2.870/5.774 | 2.682 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.40x) |
| prototype | 3 | 10.227 | 9.851/10.263 | 5.077 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1457185 | 8971538 | ok (2.48x) |
