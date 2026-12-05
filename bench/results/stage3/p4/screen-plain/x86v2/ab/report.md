| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 26.993 | 26.993/26.993 | 13.438 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 6.034 | 6.034/6.034 | 2.826 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.47x) |
| prototype | 1 | 13.203 | 13.203/13.203 | 6.428 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1411151 | 8365868 | ok (2.04x) |
