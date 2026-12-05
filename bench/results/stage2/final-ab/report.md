| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 12.866 | 12.842/12.898 | 12.810 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 2.894 | 2.881/2.902 | 2.703 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.45x) |
| prototype | 3 | 4.344 | 4.319/4.382 | 4.290 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1367977 | 8608901 | ok (2.96x) |
