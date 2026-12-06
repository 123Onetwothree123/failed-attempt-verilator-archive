// Minimal XiangShan mini-chisel6 harness for the EIR model.
//
// The design's DRAM is a DPI-C memory (MemRWHelper). The EIR backend models it
// as the __ext_ram memory, loaded here from the same raw image RTLMeter feeds
// to ram.cpp. Everything else is the RTLMeter tb: 50 reset posedges, then
// difftest_uart_out is written to the uart stream until max_cycles.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "model.h"

int main(int argc, char** argv) {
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
  std::FILE* uart = stdout;
  if (uart_path != nullptr) {
    uart = std::fopen(uart_path, "wb");
    if (uart == nullptr) {
      std::fprintf(stderr, "open %s failed\n", uart_path);
      return 2;
    }
  }

  GsimModel model;
  if (!model.load_mem_raw("__ext_ram", image)) {
    std::fprintf(stderr, "load_mem_raw %s failed\n", image);
    return 2;
  }
  model.set_clock(1);
  model.set_difftest_perfCtrl_clean(0);
  model.set_difftest_perfCtrl_dump(0);
  model.set_difftest_logCtrl_begin(0);
  model.set_difftest_logCtrl_end(0);
  model.set_difftest_logCtrl_level(0);
  model.set_difftest_uart_in_ch(0xff);

  model.set_reset(1);
  for (int i = 0; i < 50; ++i) model.step();
  model.set_reset(0);

  uint64_t cycles = 50;
  uint64_t chars = 0;
  uint64_t hash = 1469598103934665603ull;
  while (cycles < max_cycles) {
    model.step();
    if (model.get_difftest_uart_out_valid() != 0) {
      const int ch = static_cast<int>(model.get_difftest_uart_out_ch() & 0xffu);
      if (ch != 0x0d) {
        std::fputc(ch, uart);
        hash = (hash ^ static_cast<uint64_t>(ch)) * 1099511628211ull;
        ++chars;
      }
    }
    ++cycles;
  }
  if (uart != stdout) std::fclose(uart);
  std::fprintf(stderr, "XSIM cycles=%llu uart_bytes=%llu uart_fnv=%016llx\n",
               static_cast<unsigned long long>(cycles),
               static_cast<unsigned long long>(chars),
               static_cast<unsigned long long>(hash));
  return 0;
}
