| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 13.098 | 12.999/13.270 | 13.041 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 2.973 | 2.941/2.997 | 2.756 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.41x) |
| prototype | 3 | 6.144 | 6.067/6.157 | 6.076 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410415 | 8365868 | ok (2.13x) |
