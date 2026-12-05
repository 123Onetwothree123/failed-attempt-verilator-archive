// Per-node gating microbenchmark (P1, Stage 3).
//
// Emulates one emitted group body: 18 materialized nodes, ~13 ops each
// (242 ops).  Compares three control forms at the same -O3 flags:
//   all    : ungated straight-line body (baseline)
//   if     : ordered `if (m & bit) { block }` chain
//   while  : `while (m) { i = ctz(m); m &= m-1; switch (i) { block } }`
// plus an empty call to expose loop/call overhead.  Mask bits are drawn with
// probability p, either independent (random) or in run-length-8 bursts
// (branch-predictor friendly), to separate steady-state cost from
// mispredict cost.
//
// Build/run (from the worktree root):
//   g++ -O3 -std=c++17 experiments/p1/microbench.cpp -o out/stage3/microbench
//   taskset -c 2 out/stage3/microbench > out/stage3/microbench.csv

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace {

constexpr int kN = 18;
constexpr int kMasks = 4096;
constexpr int kReps = 96;

struct State {
  uint64_t a[kN];
};

// 13 arithmetic ops per node block; dependent on the node's own state so the
// compiler cannot collapse blocks across nodes.
static inline void block(State& s, int i, uint64_t seed, uint64_t& acc) {
  uint64_t x = s.a[i];
  x = x * 6364136223846793005ULL + seed + (uint64_t)i;
  x += x << 7;
  x ^= x >> 33;
  x = x * 1442695040888963407ULL + 0x9E3779B97F4A7C15ULL;
  x += x << 13;
  x ^= x >> 17;
  x = x * 6364136223846793005ULL + seed;
  x += x << 3;
  x ^= x >> 29;
  s.a[i] = x;
  acc ^= x + (x >> 11);
}

__attribute__((noinline)) uint64_t v_empty(State& s, uint32_t m,
                                           uint64_t seed) {
  (void)s;
  return seed + m;
}

__attribute__((noinline)) uint64_t v_all(State& s, uint32_t m,
                                         uint64_t seed) {
  (void)m;
  uint64_t acc = seed;
  for (int i = 0; i < kN; ++i) block(s, i, seed, acc);
  return acc;
}

__attribute__((noinline)) uint64_t v_if(State& s, uint32_t m, uint64_t seed) {
  uint64_t acc = seed;
  if (m & (1u << 0)) block(s, 0, seed, acc);
  if (m & (1u << 1)) block(s, 1, seed, acc);
  if (m & (1u << 2)) block(s, 2, seed, acc);
  if (m & (1u << 3)) block(s, 3, seed, acc);
  if (m & (1u << 4)) block(s, 4, seed, acc);
  if (m & (1u << 5)) block(s, 5, seed, acc);
  if (m & (1u << 6)) block(s, 6, seed, acc);
  if (m & (1u << 7)) block(s, 7, seed, acc);
  if (m & (1u << 8)) block(s, 8, seed, acc);
  if (m & (1u << 9)) block(s, 9, seed, acc);
  if (m & (1u << 10)) block(s, 10, seed, acc);
  if (m & (1u << 11)) block(s, 11, seed, acc);
  if (m & (1u << 12)) block(s, 12, seed, acc);
  if (m & (1u << 13)) block(s, 13, seed, acc);
  if (m & (1u << 14)) block(s, 14, seed, acc);
  if (m & (1u << 15)) block(s, 15, seed, acc);
  if (m & (1u << 16)) block(s, 16, seed, acc);
  if (m & (1u << 17)) block(s, 17, seed, acc);
  return acc;
}

__attribute__((noinline)) uint64_t v_while(State& s, uint32_t m,
                                           uint64_t seed) {
  uint64_t acc = seed;
  while (m) {
    const int i = __builtin_ctz(m);
    m &= m - 1;
    switch (i) {
      case 0: block(s, 0, seed, acc); break;
      case 1: block(s, 1, seed, acc); break;
      case 2: block(s, 2, seed, acc); break;
      case 3: block(s, 3, seed, acc); break;
      case 4: block(s, 4, seed, acc); break;
      case 5: block(s, 5, seed, acc); break;
      case 6: block(s, 6, seed, acc); break;
      case 7: block(s, 7, seed, acc); break;
      case 8: block(s, 8, seed, acc); break;
      case 9: block(s, 9, seed, acc); break;
      case 10: block(s, 10, seed, acc); break;
      case 11: block(s, 11, seed, acc); break;
      case 12: block(s, 12, seed, acc); break;
      case 13: block(s, 13, seed, acc); break;
      case 14: block(s, 14, seed, acc); break;
      case 15: block(s, 15, seed, acc); break;
      case 16: block(s, 16, seed, acc); break;
      case 17: block(s, 17, seed, acc); break;
      default: break;
    }
  }
  return acc;
}

uint64_t next_rand(uint64_t& x) {
  x ^= x << 13;
  x ^= x >> 7;
  x ^= x << 17;
  return x;
}

void make_masks(uint32_t* masks, double p, int burst, uint64_t seed) {
  if (!burst) {
    for (int i = 0; i < kMasks; ++i) {
      uint32_t m = 0;
      for (int b = 0; b < kN; ++b) {
        seed = next_rand(seed);
        if ((double)(seed >> 11) / 9007199254740992.0 < p) m |= 1u << b;
      }
      masks[i] = m;
    }
  } else {
    // Run-length 8 per bit: correlated, branch predictor friendly.
    uint32_t m = 0;
    for (int i = 0; i < kMasks; ++i) {
      if ((i & 7) == 0) {
        m = 0;
        for (int b = 0; b < kN; ++b) {
          seed = next_rand(seed);
          if ((double)(seed >> 11) / 9007199254740992.0 < p) m |= 1u << b;
        }
      }
      masks[i] = m;
    }
  }
}

typedef uint64_t (*Fn)(State&, uint32_t, uint64_t);

uint64_t run(Fn fn, State& s, const uint32_t* masks, uint64_t& sink) {
  const auto t0 = std::chrono::steady_clock::now();
  uint64_t acc = 0;
  for (int r = 0; r < kReps; ++r) {
    for (int i = 0; i < kMasks; ++i) {
      acc ^= fn(s, masks[i], (uint64_t)i + 0x1234567);
    }
  }
  const auto t1 = std::chrono::steady_clock::now();
  sink ^= acc;
  return (uint64_t)std::chrono::duration_cast<std::chrono::nanoseconds>(
      t1 - t0).count();
}

}  // namespace

int main(int argc, char** argv) {
  const char* out = (argc > 1) ? argv[1] : nullptr;
  FILE* f = out ? std::fopen(out, "w") : stdout;
  if (f == nullptr) {
    std::perror(out);
    return 2;
  }
  std::fprintf(f, "pattern,p,variant,entries,ns,ns_per_entry\n");
  static uint32_t masks[kMasks];
  State s;
  for (int i = 0; i < kN; ++i) s.a[i] = 0x9E3779B97F4A7C15ULL * (i + 1);
  const double ps[] = {0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0};
  const char* names[] = {"empty", "all", "if", "while"};
  Fn fns[] = {v_empty, v_all, v_if, v_while};
  for (int burst = 0; burst <= 1; ++burst) {
    for (double p : ps) {
      make_masks(masks, p, burst, 0xDEADBEEF12345678ULL ^ (uint64_t)(p * 1000)
                 ^ ((uint64_t)burst << 40));
      for (int v = 0; v < 4; ++v) {
        uint64_t sink = 0;
        run(fns[v], s, masks, sink);  // warm
        const uint64_t ns = run(fns[v], s, masks, sink);
        const uint64_t entries = (uint64_t)kReps * kMasks;
        std::fprintf(f, "%s,%.2f,%s,%llu,%llu,%.6f\n",
                     burst ? "burst8" : "random", p, names[v],
                     (unsigned long long)entries,
                     (unsigned long long)ns,
                     (double)ns / (double)entries);
      }
    }
  }
  if (f != stdout) std::fclose(f);
  return 0;
}
