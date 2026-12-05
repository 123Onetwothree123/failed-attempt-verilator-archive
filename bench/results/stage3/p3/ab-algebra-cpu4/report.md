| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 6.099 | 6.077/6.205 | 6.047 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410415 | 0 | ok (1.00x) |
| gsim | 3 | 2.957 | 2.931/2.962 | 2.749 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (2.06x) |
| prototype | 3 | 6.347 | 6.301/6.395 | 6.293 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1450351 | 0 | ok (0.96x) |
