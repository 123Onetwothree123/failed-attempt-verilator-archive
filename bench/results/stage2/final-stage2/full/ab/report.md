| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 12.765 | 12.760/12.887 | 12.714 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 2.871 | 2.864/2.887 | 2.683 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.45x) |
| prototype | 3 | 5.924 | 5.910/5.935 | 5.860 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410415 | 8365868 | ok (2.15x) |
