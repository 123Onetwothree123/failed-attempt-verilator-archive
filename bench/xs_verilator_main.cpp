// Verilator reference harness for the XiangShan mini-chisel6 DUT.
//
// Same contract as bench/xs_main.cpp: DPI memory mmap (as RTLMeter ram.cpp),
// 50 reset posedges, then sample difftest_uart_out on every posedge.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sys/mman.h>
#include <vector>

#include "VSimTop.h"
#include "verilated.h"
#ifdef P17_PUBLIC
#include "VSimTop___024root.h"
#endif

namespace {
constexpr uint64_t kEmuRamSize = 8ull * 1024 * 1024 * 1024;  // bytes

struct Ram {
  uint64_t* mem;
  explicit Ram(const char* image) {
    mem = static_cast<uint64_t*>(mmap(nullptr, kEmuRamSize,
                                      PROT_READ | PROT_WRITE,
                                      MAP_ANON | MAP_PRIVATE, -1, 0));
    if (mem == MAP_FAILED) {
      std::fprintf(stderr, "mmap ram failed\n");
      std::exit(2);
    }
    std::FILE* f = std::fopen(image, "rb");
    if (f == nullptr) {
      std::fprintf(stderr, "open %s failed\n", image);
      std::exit(2);
    }
    const size_t n = std::fread(mem, 1, kEmuRamSize, f);
    (void)n;
    std::fclose(f);
  }
};
Ram* g_ram = nullptr;
}  // namespace

extern "C" uint64_t ram_read(uint64_t idx) {
  return g_ram->mem[idx % (kEmuRamSize / 8)];
}
extern "C" void ram_write(uint64_t idx, uint64_t data, uint64_t mask) {
  uint64_t& w = g_ram->mem[idx % (kEmuRamSize / 8)];
  w = (w & ~mask) | (data & mask);
}

int main(int argc, char** argv) {
  Verilated::commandArgs(argc, argv);
  if (argc < 2) {
    std::fprintf(stderr, "usage: %s image.bin [max-cycles] [--uart-out F]\n",
                 argv[0]);
    return 2;
  }
  const char* image = argv[1];
  uint64_t max_cycles = ~uint64_t(0);
  const char* uart_path = nullptr;
  uint64_t probe_cycles = 130;
  for (int i = 2; i < argc; ++i) {
    if (std::strcmp(argv[i], "--uart-out") == 0 && i + 1 < argc) {
      uart_path = argv[++i];
    } else if (std::strcmp(argv[i], "--probe-cycles") == 0 && i + 1 < argc) {
      probe_cycles = std::strtoull(argv[++i], nullptr, 0);
    } else {
      max_cycles = std::strtoull(argv[i], nullptr, 0);
    }
  }
  Ram ram(image);
  g_ram = &ram;
  // The RTLMeter tb patches the iteration count into word 0x200/8.
  ram.mem[0x200 / 8] = 1;
  std::FILE* uart = stdout;
  if (uart_path != nullptr) {
    uart = std::fopen(uart_path, "wb");
    if (uart == nullptr) return 2;
  }

  VSimTop* top = new VSimTop;
  top->clock = 0;
  top->reset = 1;
  top->difftest_perfCtrl_clean = 0;
  top->difftest_perfCtrl_dump = 0;
  top->difftest_logCtrl_begin = 0;
  top->difftest_logCtrl_end = 0;
  top->difftest_logCtrl_level = 0;
  top->difftest_uart_in_ch = 0xff;

  uint64_t cycles = 0;
#ifdef P17_PUBLIC
  auto dump_probes = [&]() {
    if (cycles >= probe_cycles) return;
    auto* r = top->rootp;
    std::fprintf(stderr,
        "V %llu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu "
        "%lu %lu %lu %lu %lu %lu %lu %lu\n",
        (unsigned long long)cycles,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__reset_sync_resetSync__DOT__pipe_reset,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__backend__DOT__ctrlBlock__DOT__rob__DOT__instrCntReg,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__backend__DOT__ctrlBlock__DOT__rob__DOT__commitInstrCounter,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__backend__DOT__ctrlBlock__DOT__data_cf_pc,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ifu__DOT__f1_ftq_req_startAddr,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ifu__DOT__f1_ftq_req_nextStartAddr,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ifu__DOT__f2_half_snpc_0,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ftq__DOT__entry_fetch_status_0,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__icache__DOT__missUnit__DOT__entries_0__DOT__state,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__icache__DOT__mainPipe__DOT__missSlot_valid,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ifu__DOT__f0_fire,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ifu__DOT__f1_fire,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__bpu__DOT__predictors__DOT__ftb__DOT__io_s0_fire_1,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__bpu__DOT__predictors__DOT__ftb__DOT__io_s1_fire_1,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ftq__DOT__bpu_in_fire,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__bpu__DOT__predictors__DOT__ftb__DOT__s1_pc_dup_0,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__bpu__DOT__predictors__DOT__ftb__DOT__s2_pc_dup_0,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ftq__DOT__ifuPtr_value,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ftq__DOT__bpuPtr_value,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ftq__DOT__commPtr_value,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__backend__DOT__ctrlBlock__DOT__frontendFlushValid,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__backend__DOT__ctrlBlock__DOT__redirectGen__DOT__s1_redirect_valid_reg,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__ifu__DOT__f3_pc_0,
        (unsigned long)r->SimTop__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__bpu__DOT__predictors__DOT__ftb__DOT__REG_1);
  };
#endif
  uint64_t chars = 0;
  uint64_t hash = 1469598103934665603ull;
  uint64_t valid_high = 0;
  uint64_t first_valid = 0;
  auto tick = [&]() {
    top->clock = 0;
    top->eval();
#ifdef P17_PUBLIC
    dump_probes();
#endif
    top->clock = 1;
    // Sample the pre-edge outputs, as the RTL testbench's posedge block does.
    if (top->reset == 0 && top->difftest_uart_out_valid != 0) {
      ++valid_high;
      if (first_valid == 0) first_valid = cycles;
      const int ch = static_cast<int>(top->difftest_uart_out_ch & 0xffu);
      if (ch != 0x0d) {
        std::fputc(ch, uart);
        hash = (hash ^ static_cast<uint64_t>(ch)) * 1099511628211ull;
        ++chars;
      }
    }
    top->eval();
    ++cycles;
    if (cycles == 50) top->reset = 0;
  };

  while (cycles < 50 && cycles < max_cycles) tick();
  while (cycles < max_cycles) tick();

  top->final();
  if (uart != stdout) std::fclose(uart);
  uint64_t changed = 0, nonzero = 0, last = 0;
  const uint64_t words = 1u << 21;
  std::vector<uint8_t> img;
  {
    std::FILE* f = std::fopen(image, "rb");
    if (f != nullptr) {
      uint8_t buf[4096];
      size_t n;
      while ((n = std::fread(buf, 1, sizeof(buf), f)) > 0)
        img.insert(img.end(), buf, buf + n);
      std::fclose(f);
    }
  }
  for (uint64_t i = 0; i < words; ++i) {
    const uint64_t v = ram.mem[i];
    uint64_t iv = 0;
    for (int b = 0; b < 8 && i * 8 + b < img.size(); ++b)
      iv |= static_cast<uint64_t>(img[i * 8 + b]) << (8 * b);
    if (v != iv) ++changed;
    if (v != 0) { ++nonzero; last = i; }
  }
  std::fprintf(stderr,
               "VSIM cycles=%llu uart_bytes=%llu uart_fnv=%016llx "
               "valid=%llu first=%llu dram_changed=%llu dram_nonzero=%llu "
               "dram_last=0x%llx\n",
               static_cast<unsigned long long>(cycles),
               static_cast<unsigned long long>(chars),
               static_cast<unsigned long long>(hash),
               static_cast<unsigned long long>(valid_high),
               static_cast<unsigned long long>(first_valid),
               static_cast<unsigned long long>(changed),
               static_cast<unsigned long long>(nonzero),
               static_cast<unsigned long long>(last));
  delete top;
  return 0;
}
