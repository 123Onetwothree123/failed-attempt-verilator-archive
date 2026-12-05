| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 13.188 | 13.127/13.241 | 13.068 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 2.955 | 2.952/2.960 | 2.792 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.46x) |
| prototype | 3 | 6.215 | 6.199/6.245 | 6.146 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410559 | 8365868 | ok (2.12x) |
