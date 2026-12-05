| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 13.328 | 13.306/13.414 | 13.255 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 3.013 | 3.011/3.028 | 2.833 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 26718524 | ok (4.42x) |
