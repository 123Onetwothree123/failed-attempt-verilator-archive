| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 13.064 | 13.039/13.090 | 12.977 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 2.946 | 2.934/2.971 | 2.768 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.43x) |
| prototype | 3 | 6.114 | 6.091/6.140 | 6.047 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410415 | 8365868 | ok (2.14x) |
