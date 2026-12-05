| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 25.953 | 25.953/25.953 | 12.919 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 5.870 | 5.870/5.870 | 2.775 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.42x) |
| prototype | 1 | 12.118 | 12.118/12.118 | 5.999 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1396630 | 8365868 | ok (2.14x) |
