| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| baseline | 3 | 12.761 | 12.724/12.920 | 12.709 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1853308 | 0 | ok (1.00x) |
| gsim | 3 | 2.870 | 2.868/2.887 | 2.706 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 816104 | 0 | ok (4.45x) |
| prototype | 3 | 5.024 | 5.016/5.060 | 4.971 | 1510403 | 0x0000000080003aa6 | 0a299bbfbc1b5533 | 1457185 | 8971538 | ok (2.54x) |
