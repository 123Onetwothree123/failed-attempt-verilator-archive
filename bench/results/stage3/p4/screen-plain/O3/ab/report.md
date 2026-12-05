| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 26.021 | 26.021/26.021 | 12.944 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 5.833 | 5.833/5.833 | 2.734 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.46x) |
| prototype | 1 | 12.213 | 12.213/12.213 | 6.032 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410415 | 8365868 | ok (2.13x) |
