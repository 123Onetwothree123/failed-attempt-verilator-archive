/* P18: measure TSC frequency and the branch-mispredict penalty on this host.
 * Build: clang -O2 -std=c17 bench/p18_micro.c -o out/p18/micro
 */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <time.h>

static inline uint64_t tsc(void) {
  unsigned a, d;
  __asm__ __volatile__("rdtscp" : "=a"(a), "=d"(d) : : "rcx", "memory");
  return ((uint64_t)d << 32) | a;
}

static double now(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return ts.tv_sec + ts.tv_nsec * 1e-9;
}

static volatile uint64_t sink;
volatile int zero = 0;

__attribute__((noinline)) static uint64_t branchy(uint64_t n, int random) {
  uint64_t x = 0x9e3779b97f4a7c15ull, a = 0;
  for (uint64_t i = 0; i < n; ++i) {
    uint64_t v = random ? (x ^= x << 13, x ^= x >> 7, x ^= x << 17)
                        : (i & 1);
    if (v & 1)
      a += v;
    else
      a -= 1;
  }
  sink = a;
  return a;
}

__attribute__((noinline)) static uint64_t chain(uint64_t n, int mul) {
  uint64_t x = 1;
  if (mul) {
    for (uint64_t i = 0; i < n; ++i) __asm__ __volatile__("imul $3, %0, %0" : "+r"(x));
  } else {
    for (uint64_t i = 0; i < n; ++i) __asm__ __volatile__("add $1, %0" : "+r"(x));
  }
  sink = x;
  return x;
}

int main(void) {
  double t0 = now();
  uint64_t c0 = tsc();
  while (now() - t0 < 0.30) {
  }
  double dt = now() - t0;
  double ghz = (tsc() - c0) / dt / 1e9;
  printf("tsc_ghz %.4f\n", ghz);

  const uint64_t n = 20000000;
  uint64_t a = tsc();
  branchy(n, 0);
  uint64_t b = tsc();
  branchy(n, 1);
  uint64_t c = tsc();
  double cyc_pred = (double)(b - a) / n;
  double cyc_rand = (double)(c - b) / n;
  /* the random branch is taken ~50% with no history; the predictable one is
   * perfectly predicted except for the loop-back branch, which both share. */
  printf("cycles_per_iter predictable %.2f random %.2f delta %.2f\n",
         cyc_pred, cyc_rand, cyc_rand - cyc_pred);
  printf("implied_mispredict_cycles_at_50pct %.2f\n",
         (cyc_rand - cyc_pred) / 0.5);
  const uint64_t m = 100000000;
  uint64_t d = tsc();
  chain(m, 0);
  uint64_t e = tsc();
  chain(m, 1);
  uint64_t f = tsc();
  printf("tsc_per_iter add %.3f imul3 %.3f\n",
         (double)(e - d) / m, (double)(f - e) / m);
  return 0;
}
