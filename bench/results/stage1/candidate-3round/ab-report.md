| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 13.059 | 12.845/13.113 | 13.004 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 2.882 | 2.875/2.907 | 2.722 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.53x) |
| prototype | 3 | 20.345 | 20.168/20.460 | 20.289 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1557096 | 9192280 | ok (0.64x) |
