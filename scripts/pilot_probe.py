"""Read only explicitly selected loopback forwards. Never persist raw responses."""

import hashlib
import http.client
import json
import math
import re
import signal
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "examples/placeville"
MANIFEST = json.loads((SITE / "manifest.json").read_text())
FIELDS = {
    "service_active",
    "diagnostics_up",
    "connections",
    "restarts_total",
    "cpu_seconds_total",
    "memory_bytes",
    "disk_used_bytes",
    "disk_available_bytes",
    "rx_bytes_total",
    "tx_bytes_total",
    "sample_timestamp_seconds",
}
CHECKS = (
    "identity",
    "neighbors",
    "service",
    "restarts",
    "tunnel",
    "application",
    "disk",
    "backup",
)
SEVERITY = ("ok", "skipped", "unknown", "degraded", "failed")
ERRORS = (OSError, ValueError, http.client.HTTPException, subprocess.SubprocessError)


def configuration(path):
    c = json.loads(path.read_text()) if path else {}
    if not isinstance(c, dict) or c.keys() - {
        "api_port",
        "metrics_port",
        "destination",
        "expected",
        "identity_file",
        "backup_file",
        "max_backup_hours",
        "min_free_bytes",
    }:
        raise ValueError
    for key in ("api_port", "metrics_port", "max_backup_hours", "min_free_bytes"):
        if key in c and (
            type(c[key]) is not int
            or not 0 < c[key] <= (65535 if key.endswith("port") else 2**63)
        ):
            raise ValueError
    for key in ("backup_file", "identity_file"):
        if key in c and not Path(c[key]).is_absolute():
            raise ValueError
    if "destination" in c or "expected" in c:
        if (
            "api_port" not in c
            or c.get("expected") not in MANIFEST["revisions"]
            or not re.fullmatch(
                r"/v1/contract/web/[1-9A-HJ-NP-Za-km-z]{32,48}/"
                + re.escape(MANIFEST["path"]),
                c.get("destination", ""),
            )
        ):
            raise ValueError
    return c


def get(port, path, limit=65536, timeout=4):
    # A socket timeout alone permits a slow trickle to hold the sampling loop.
    def expired(*_):
        raise TimeoutError

    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    old = signal.signal(signal.SIGALRM, expired)
    signal.alarm(timeout)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError
        if not limit:
            return b""
        data = response.read(limit + 1)
        if not data or len(data) > limit:
            raise ValueError
        return data
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
        connection.close()


def observe(data, expected):
    digest = hashlib.sha256(data).hexdigest()
    revision = next((k for k, v in MANIFEST["revisions"].items() if v == digest), None)
    # Do not fingerprint unrelated responses in monitoring records.
    return {
        "revision": revision,
        "sha256": digest if revision else None,
        "application": "ok" if revision and revision == expected else "failed",
    }


def read_app(c):
    try:
        return observe(get(c["api_port"], c["destination"]), c["expected"])
    except ERRORS:
        return {"application": "failed", "revision": None, "sha256": None}


def parse_metrics(raw, now):
    values = {}
    for line in raw.decode().splitlines():
        release = re.fullmatch(
            r'everyware_release_info\{version="([0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6})"\} 1',
            line,
        )
        if release:
            values["release"] = release[1]
            continue
        parts = line.split()
        if not parts or not parts[0].startswith("everyware_"):
            continue
        name = parts[0][10:]
        if name not in FIELDS:
            continue
        if name in values or len(parts) != 2:
            raise ValueError
        value = float(parts[1]) if name == "cpu_seconds_total" else int(parts[1])
        if (
            not 0 <= value <= 2**64
            or not math.isfinite(value)
            or (name in ("diagnostics_up", "service_active") and value > 1)
        ):
            raise ValueError
        values[name] = value
    if abs(values.get("sample_timestamp_seconds", 0) - now) > 30:
        raise ValueError
    if not values.get("diagnostics_up"):
        values.pop("connections", None)
    return values


def sample(c, network, application=True):
    now = int(time.time())
    checks = dict.fromkeys(CHECKS, "skipped")
    row = {"at": now, "checks": checks, "metrics": {}}
    if "backup_file" in c:
        checks["backup"] = "unknown"
        try:
            path = Path(c["backup_file"])
            age = now - int(path.stat().st_mtime)
            if path.is_file() and path.stat().st_size and age >= 0:
                row["backup_age_s"] = age
                checks["backup"] = (
                    "degraded" if age > 3600 * c.get("max_backup_hours", 168) else "ok"
                )
        except OSError:
            pass
    if not network:
        return row
    if "identity_file" in c:
        checks["identity"] = "unknown"
        try:
            baseline = Path(c["identity_file"])
            if not baseline.is_file() or baseline.stat().st_size > 66:
                raise ValueError
            trusted = baseline.read_text().strip()
            if re.fullmatch("[0-9a-f]{64}", trusted):
                actual = subprocess.check_output(
                    [ROOT / "scripts/peer", "identity"],
                    timeout=5,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    stdin=subprocess.DEVNULL,
                ).strip()
                if re.fullmatch("[0-9a-f]{64}", actual):
                    checks["identity"] = "ok" if trusted == actual else "failed"
        except ERRORS:
            pass
    if "api_port" in c:
        try:
            get(c["api_port"], "/", 0, 2)
            checks["tunnel"] = "ok"
        except ERRORS:
            checks["tunnel"] = "failed"
    if application and "destination" in c:
        result = read_app(c)
        checks["application"] = result.pop("application")
        row.update(result)
    if "metrics_port" in c:
        checks.update(
            dict.fromkeys(("service", "neighbors", "restarts", "disk"), "unknown")
        )
        try:
            m = parse_metrics(
                get(c["metrics_port"], "/metrics", timeout=14), time.time()
            )
        except ERRORS:
            return row
        row["metrics"] = m
        if "service_active" in m:
            checks["service"] = "ok" if m["service_active"] else "failed"
        if "connections" in m:
            checks["neighbors"] = "degraded" if not m["connections"] else "unknown"
        if "restarts_total" in m:
            checks["restarts"] = "ok" if not m["restarts_total"] else "degraded"
        if "disk_available_bytes" in m:
            checks["disk"] = (
                "ok"
                if m["disk_available_bytes"] >= c.get("min_free_bytes", 10 * 1024**3)
                else "degraded"
            )
    return row


def consecutive(previous, current):
    return (
        0 < current["at"] - previous["at"] <= 35
        and current.get("run") == previous.get("run")
        and current.get("slot", 1) == previous.get("slot", 0) + 1
    )


def neighboring(row):
    m = row["metrics"]
    return (
        m.get("service_active") == 1
        and m.get("diagnostics_up") == 1
        and m.get("connections", 0) > 0
    )


def streaks(rows):
    """Yield contiguous positive diagnostic seconds at each observation."""
    start = None
    previous = None
    for row in rows:
        if not row or not neighboring(row) or "restarts_total" not in row["metrics"]:
            start = None
        elif (
            start is None
            or not consecutive(previous, row)
            or (
                previous["metrics"].get("restarts_total")
                != row["metrics"].get("restarts_total")
            )
        ):
            start = row["at"]
        previous = row
        yield row["at"] - start if start is not None else 0


def neighbor_window(rows):
    duration = 0
    for duration in streaks(rows):
        pass
    return duration


def doctor(row, history):
    row["neighbor_seconds"] = neighbor_window(history + [row])
    if row["neighbor_seconds"] >= 1800:
        row["checks"]["neighbors"] = "ok"
    row["status"] = max(row["checks"].values(), key=SEVERITY.index)
    return row
