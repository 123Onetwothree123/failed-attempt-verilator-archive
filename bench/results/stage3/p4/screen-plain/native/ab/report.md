| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 1 | 16.664 | 16.664/16.664 | 13.137 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 1 | 3.038 | 3.038/3.038 | 2.834 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (5.48x) |
| prototype | 1 | 7.176 | 7.176/7.176 | 6.208 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1409759 | 8365868 | ok (2.32x) |
