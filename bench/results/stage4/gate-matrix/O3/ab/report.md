| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 12.602 | 12.570/12.640 | 12.514 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 2.819 | 2.815/2.827 | 2.648 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.47x) |
| prototype | 3 | 5.257 | 5.242/5.286 | 5.194 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1406383 | 8764761 | ok (2.40x) |
