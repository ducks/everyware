"""Loopback-only aggregate metrics for one dedicated host."""
import os
import re
import subprocess
import sys
import time
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def query(*args):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=11 if args[0] == "fdev" else 2, text=True)


def connections():
    # Diagnostics also contains identifiers. Never log it, even on failure.
    try:
        report = query("fdev", "-p", "7509", "network", "diagnostics")
        match = re.search(r"(?m)^ *Active connections: (\d+)\s*$", report)
        if match:
            return int(match[1])
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    return None


def sample(interface, version):
    unit = dict(line.split("=", 1) for line in query(
        "systemctl", "show", "everyware.service",
        "-p", "ActiveState,NRestarts,CPUUsageNSec,MemoryCurrent").splitlines())
    active = unit["ActiveState"] == "active"
    count = connections() if active else None
    metrics = {
        "service_active": int(active),
        "diagnostics_up": int(count is not None),
        "restarts_total": int(unit["NRestarts"]),
        "sample_timestamp_seconds": int(time.time()),
    }
    if count is not None:
        metrics["connections"] = count
    for prop, name, divisor in [("CPUUsageNSec", "cpu_seconds_total", 1e9),
                                ("MemoryCurrent", "memory_bytes", 1)]:
        if unit[prop].isdigit():
            metrics[name] = int(unit[prop]) / divisor
    disk = os.statvfs("/var/lib")
    metrics["disk_used_bytes"] = (disk.f_blocks - disk.f_bfree) * disk.f_frsize
    metrics["disk_available_bytes"] = disk.f_bavail * disk.f_frsize
    for direction in ("rx", "tx"):
        path = Path("/sys/class/net") / interface / "statistics" / (direction + "_bytes")
        metrics[direction + "_bytes_total"] = int(path.read_text())
    return (f'everyware_release_info{{version="{version}"}} 1\n' +
            "".join(f"everyware_{key} {value}\n" for key, value in metrics.items()))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/metrics":
            return self.send_error(404)
        try:
            data = sample(*sys.argv[1:]).encode()
        except Exception:
            return self.send_error(503)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.end_headers()
        self.wfile.write(data)


def collect(interface, version, until):
    # Store only allowlisted exporter samples. No raw diagnostics or HTTP input.
    path = Path("/var/lib/everyware-metrics/samples.promlog")
    while time.time() < until:
        start = time.monotonic()
        try:
            data = sample(interface, version)
            if time.time() >= until or (path.exists() and path.stat().st_size >= 32 * 1024**2):
                return
            with path.open("a") as output:
                output.write(data + "\n")
        except (OSError, subprocess.SubprocessError, ValueError, KeyError):
            pass  # Missing time slots are gaps, never synthetic zeros.
        time.sleep(max(1, 30 - (time.monotonic() - start)))


if __name__ == "__main__":
    until = int(os.environ.get("EVERYWARE_SAMPLE_UNTIL", "0"))
    if until > time.time():
        threading.Thread(target=collect, args=(*sys.argv[1:], until), daemon=True).start()
    HTTPServer(("127.0.0.1", 9100), Handler).serve_forever()
