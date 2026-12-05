| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 13.087 | 13.087/13.087 | 13.028 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 2.940 | 2.940/2.940 | 2.708 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.45x) |
| prototype | 1 | 6.129 | 6.129/6.129 | 6.076 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410415 | 8365868 | ok (2.14x) |
