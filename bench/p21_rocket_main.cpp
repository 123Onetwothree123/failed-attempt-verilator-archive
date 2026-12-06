// P21 Rocket harness for the EIR model.  Mirrors GSIM emu.cpp: the image is
// copied into the Rocket SRAM at word offset 0, reset is held 10 cycles, then
// a fixed number of cycles is run.  --hash prints an FNV-1a hash of the whole
// 32 Mi x 64 bit memory array for the bit-exact gate.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "model.h"

namespace {

std::vector<uint8_t> read_file(const char* path) {
  std::FILE* file = std::fopen(path, "rb");
  if (file == nullptr) {
    std::fprintf(stderr, "open %s failed\n", path);
    std::exit(2);
  }
  std::vector<uint8_t> data;
  uint8_t chunk[4096];
  for (;;) {
    const size_t n = std::fread(chunk, 1, sizeof(chunk), file);
    data.insert(data.end(), chunk, chunk + n);
    if (n < sizeof(chunk)) break;
  }
  std::fclose(file);
  return data;
}

uint64_t mem_hash(const std::vector<uint64_t>& mem) {
  uint64_t h = 1469598103934665603ULL;
  for (uint64_t w : mem) {
    for (int b = 0; b < 8; ++b) {
      h ^= (w >> (8 * b)) & 0xff;
      h *= 1099511628211ULL;
    }
  }
  return h;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc < 2) {
    std::fprintf(stderr, "usage: %s <image.bin> [cycles] [--hash]\n", argv[0]);
    return 2;
  }
  const std::vector<uint8_t> image = read_file(argv[1]);
  uint64_t max_cycles = 2000000;
  bool do_hash = false;
  bool toggle_clock = false;
  int reset_cycles = 10;
  for (int i = 2; i < argc; ++i) {
    if (std::strcmp(argv[i], "--hash") == 0) {
      do_hash = true;
    } else if (std::strcmp(argv[i], "--toggle-clock") == 0) {
      toggle_clock = true;
    } else if (std::strcmp(argv[i], "--reset") == 0 && i + 1 < argc) {
      reset_cycles = std::atoi(argv[++i]);
    } else {
      max_cycles = std::strtoull(argv[i], nullptr, 0);
    }
  }

  GsimModel model;
  std::vector<uint64_t>& mem = model.mem_ram();
  if (image.size() > mem.size() * 8) {
    std::fprintf(stderr, "image too large\n");
    return 2;
  }
  std::memcpy(mem.data(), image.data(), image.size());

  model.set_clock(0);
  model.set_reset(1);
  for (int i = 0; i < reset_cycles; ++i) {
    if (toggle_clock) model.set_clock(i & 1);
    model.step();
  }
  model.set_reset(0);

  for (uint64_t c = 0; c < max_cycles; ++c) {
    if (toggle_clock) model.set_clock(c & 1);
    model.step();
  }
  std::printf("state_hash=%016llx\n", (unsigned long long)model.state_hash());
  std::fprintf(stderr, "cycles=%llu\n", (unsigned long long)max_cycles);
  if (do_hash) {
    std::printf("mem_hash=%016llx\n", (unsigned long long)mem_hash(mem));
  }
  return 0;
}
