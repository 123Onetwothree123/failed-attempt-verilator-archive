| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 12.930 | 12.930/12.930 | 12.884 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 2.905 | 2.905/2.905 | 2.695 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.45x) |
| prototype | 1 | 6.215 | 6.215/6.215 | 6.139 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1469266 | 8365868 | ok (2.08x) |
