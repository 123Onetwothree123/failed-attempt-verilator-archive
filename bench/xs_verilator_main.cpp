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
  for (int i = 2; i < argc; ++i) {
    if (std::strcmp(argv[i], "--uart-out") == 0 && i + 1 < argc) {
      uart_path = argv[++i];
    } else {
      max_cycles = std::strtoull(argv[i], nullptr, 0);
    }
  }
  Ram ram(image);
  g_ram = &ram;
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
  uint64_t chars = 0;
  uint64_t hash = 1469598103934665603ull;
  auto tick = [&]() {
    top->clock = 0;
    top->eval();
    top->clock = 1;
    // Sample the pre-edge outputs, as the RTL testbench's posedge block does.
    if (top->reset == 0 && top->difftest_uart_out_valid != 0) {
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
  std::fprintf(stderr, "VSIM cycles=%llu uart_bytes=%llu uart_fnv=%016llx\n",
               static_cast<unsigned long long>(cycles),
               static_cast<unsigned long long>(chars),
               static_cast<unsigned long long>(hash));
  delete top;
  return 0;
}
