| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 13.911 | 13.186/14.260 | 13.847 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 3.161 | 2.977/3.209 | 2.954 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.40x) |
| prototype | 3 | 24.844 | 24.200/25.453 | 24.787 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 2071721 | 12439164 | ok (0.56x) |
