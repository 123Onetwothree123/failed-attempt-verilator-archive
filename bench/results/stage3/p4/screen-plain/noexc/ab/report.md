| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 26.191 | 26.191/26.191 | 13.025 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 6.143 | 6.143/6.143 | 2.865 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.26x) |
| prototype | 1 | 13.700 | 13.700/13.700 | 6.771 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410079 | 8365868 | ok (1.91x) |
