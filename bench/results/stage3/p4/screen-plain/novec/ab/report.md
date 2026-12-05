| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 13.060 | 13.060/13.060 | 13.009 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 3.012 | 3.012/3.012 | 2.827 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.34x) |
| prototype | 1 | 6.259 | 6.259/6.259 | 6.183 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1458111 | 8365868 | ok (2.09x) |
