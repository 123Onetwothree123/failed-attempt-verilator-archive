| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 13.202 | 13.202/13.202 | 13.144 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 2.969 | 2.969/2.969 | 2.772 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.45x) |
| prototype | 1 | 6.643 | 6.643/6.643 | 6.578 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1412655 | 8365868 | ok (1.99x) |
