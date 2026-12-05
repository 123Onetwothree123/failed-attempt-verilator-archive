| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 13.061 | 12.991/13.242 | 13.004 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 2.939 | 2.935/2.958 | 2.755 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.44x) |
| prototype | 3 | 6.092 | 6.038/6.096 | 6.031 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1396630 | 8365868 | ok (2.14x) |
