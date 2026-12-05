| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 6.110 | 6.099/6.179 | 6.055 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1410415 | 0 | ok (1.00x) |
| gsim | 3 | 2.951 | 2.949/3.159 | 2.764 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (2.07x) |
| prototype | 3 | 6.271 | 6.255/6.392 | 6.211 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1450351 | 0 | ok (0.97x) |
