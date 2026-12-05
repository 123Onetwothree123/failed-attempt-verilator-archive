| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 28.548 | 28.548/28.548 | 14.191 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 6.119 | 6.119/6.119 | 2.886 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.67x) |
| prototype | 1 | 12.428 | 12.428/12.428 | 6.162 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410559 | 8365868 | ok (2.30x) |
