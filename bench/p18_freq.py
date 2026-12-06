#!/usr/bin/env python3
"""Read APERF/MPERF around one benchmark run to get average core frequency."""
import os, struct, subprocess, sys, time, resource
cpu = os.environ.get("P18_CPU", "12")
msr = "/dev/cpu/%s/msr" % cpu
def rd(off):
    fd = os.open(msr, os.O_RDONLY)
    os.lseek(fd, off, 0)
    v = struct.unpack("Q", os.read(fd, 8))[0]
    os.close(fd)
    return v
cmd = sys.argv[1:]
a0, m0 = rd(0xE7), rd(0xE8)
t0 = time.monotonic()
p = subprocess.run(cmd, capture_output=True, text=True)
w = time.monotonic() - t0
a1, m1 = rd(0xE7), rd(0xE8)
r = resource.getrusage(resource.RUSAGE_CHILDREN)
da, dm = a1 - a0, m1 - m0
ghz = 3.072 * da / dm if dm else 0
print("wall %.3f maxrss_kb %d aperf %d mperf %d core_ghz %.3f"
      % (w, r.ru_maxrss, da, dm, ghz))
print(p.stderr[-2000:])
