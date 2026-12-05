| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 13.153 | 13.153/13.153 | 13.082 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 2.993 | 2.993/2.993 | 2.793 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.39x) |
| prototype | 1 | 6.171 | 6.171/6.171 | 6.103 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1411151 | 8365868 | ok (2.13x) |
