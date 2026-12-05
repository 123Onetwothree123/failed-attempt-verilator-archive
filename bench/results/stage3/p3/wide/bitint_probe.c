#include <stdio.h>
typedef unsigned _BitInt(1024) W;
int main(void) {
  W a = 1;
  a <<= 1000;
  printf("%llu\n", (unsigned long long)(a >> 999));
  return 0;
}
