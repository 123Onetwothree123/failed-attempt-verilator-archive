| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 16.142 | 16.142/16.142 | 13.046 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 6.028 | 6.028/6.028 | 2.782 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (2.68x) |
| prototype | 1 | 13.361 | 13.361/13.361 | 6.604 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1430479 | 8365868 | ok (1.21x) |
