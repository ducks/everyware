"""Synthetic loopback observations, no request or identity logging."""
import json
import os
import subprocess
import time
from pathlib import Path


def counters(pid, home):
    fields = Path(f"/proc/{pid}/stat").read_text().split()
    cpu = (int(fields[13]) + int(fields[14])) / os.sysconf("SC_CLK_TCK")
    ram = int(fields[23]) * os.sysconf("SC_PAGE_SIZE")
    disk = sum(p.stat().st_blocks * 512 for p in home.rglob("*"))
    net = Path("/proc/net/dev").read_text().split("lo:")[1].split()
    return cpu, ram, disk, int(net[0]), int(net[8])


def measure(pid, home, active):
    start = time.monotonic()
    before = counters(pid, home)
    rss = []
    for _ in range(20):
        if active:
            subprocess.run(["curl", "--noproxy", "*", "-fsS", "--max-time", "3",
                            "http://127.0.0.1:7509/"], stdout=subprocess.DEVNULL, check=True)
        rss.append(counters(pid, home)[1])
        time.sleep(.25)
    after = counters(pid, home)
    duration = time.monotonic() - start
    print(json.dumps(dict(dashboard_requests=20 if active else 0, seconds=round(duration, 2),
                          cpu_pct_one_core=round(100*(after[0]-before[0])/duration, 2),
                          mean_rss_bytes=sum(rss)//len(rss), peak_sample_rss_bytes=max(rss),
                          disk_growth_bytes=after[2]-before[2],
                          lab_rx_bytes=after[3]-before[3], lab_tx_bytes=after[4]-before[4])))
