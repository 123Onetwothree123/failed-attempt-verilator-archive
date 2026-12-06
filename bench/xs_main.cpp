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
#include <vector>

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
  uint64_t iterations = 1;
  uint64_t probe_cycles = 130;
  for (int i = 2; i < argc; ++i) {
    if (std::strcmp(argv[i], "--uart-out") == 0 && i + 1 < argc) {
      uart_path = argv[++i];
    } else if (std::strcmp(argv[i], "--iterations") == 0 && i + 1 < argc) {
      iterations = std::strtoull(argv[++i], nullptr, 0);
    } else if (std::strcmp(argv[i], "--probe-cycles") == 0 && i + 1 < argc) {
      probe_cycles = std::strtoull(argv[++i], nullptr, 0);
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
  // The RTLMeter tb patches the iteration count into word 0x200/8.
  model.set_mem("__ext_ram", 0x200 / 8, iterations);
  // RTLMeter flash.cpp: boot stub at 0x10000000 (addiw/slli/jr to 0x80000000).
  model.set_mem("__ext_flash", 0, 0x01f292930010029bull);
  model.set_mem("__ext_flash", 1, 0x00028067ull);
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
  const int nprobe = gs_probe_count();
  auto dump_probes = [&]() {
    if (cycles >= probe_cycles) return;
    for (int k = 0; k < nprobe; ++k)
      std::fprintf(stderr, "P %llu %d %s %llu\n",
                   static_cast<unsigned long long>(cycles), k,
                   gs_probe_name(k),
                   static_cast<unsigned long long>(model.probe(k)));
  };
  dump_probes();
  uint64_t chars = 0;
  uint64_t hash = 1469598103934665603ull;
  uint64_t valid_high = 0;
  uint64_t first_valid = 0;
  while (cycles < max_cycles) {
    const bool valid = model.get_difftest_uart_out_valid() != 0;
    if (valid) {
      ++valid_high;
      if (first_valid == 0) first_valid = cycles;
      const int ch = static_cast<int>(model.get_difftest_uart_out_ch() & 0xffu);
      if (ch != 0x0d) {
        std::fputc(ch, uart);
        hash = (hash ^ static_cast<uint64_t>(ch)) * 1099511628211ull;
        ++chars;
      }
    }
    model.step();
    ++cycles;
    dump_probes();
  }
  if (uart != stdout) std::fclose(uart);

  // Progress probe: how much of DRAM has been written past the image?
  std::FILE* f = std::fopen(image, "rb");
  std::vector<uint8_t> img;
  if (f != nullptr) {
    uint8_t buf[4096];
    size_t n;
    while ((n = std::fread(buf, 1, sizeof(buf), f)) > 0)
      img.insert(img.end(), buf, buf + n);
    std::fclose(f);
  }
  uint64_t changed = 0, nonzero = 0, last = 0;
  const uint64_t words = 1u << 21;
  for (uint64_t i = 0; i < words; ++i) {
    uint64_t v = 0;
    if (!model.get_mem("__ext_ram", i, &v)) break;
    uint64_t iv = 0;
    for (int b = 0; b < 8 && i * 8 + b < img.size(); ++b)
      iv |= static_cast<uint64_t>(img[i * 8 + b]) << (8 * b);
    if (v != iv) ++changed;
    if (v != 0) { ++nonzero; last = i; }
  }
  std::fprintf(stderr,
               "XSIM cycles=%llu uart_bytes=%llu uart_fnv=%016llx "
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
  return 0;
}
