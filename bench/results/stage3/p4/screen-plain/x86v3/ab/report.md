| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 26.575 | 26.575/26.575 | 13.211 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 5.873 | 5.873/5.873 | 2.736 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.53x) |
| prototype | 1 | 13.802 | 13.802/13.802 | 6.808 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1411119 | 8365868 | ok (1.93x) |
