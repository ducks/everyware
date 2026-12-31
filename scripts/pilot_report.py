"""No imputation across missing slots or counter resets."""

import math
from statistics import median

from pilot_probe import MANIFEST, consecutive, neighboring, streaks
from pilot_store import PHASES, STEP, utc

COUNTERS = ("cpu_seconds_total", "rx_bytes_total", "tx_bytes_total", "restarts_total")
FIXED = (
    "plan",
    "ipv4",
    "storage",
    "encrypted_backups",
    "monitoring",
    "support",
    "taxes",
)


def costs(rates, stats):
    required = (*FIXED, "included_bytes", "price_per_byte", "charge_ingress")
    missing = [key for key in required if rates.get(key) is None]
    if missing:
        return {"missing": missing}
    if type(rates["charge_ingress"]) is not bool or any(
        type(rates[k]) not in (float, int)
        or not math.isfinite(rates[k])
        or rates[k] < 0
        for k in required[:-1]
    ):
        raise ValueError
    keys = ["tx_bytes_total"]
    if rates["charge_ingress"]:
        keys.append("rx_bytes_total")
    if any(not stats[k]["measured_s"] for k in keys):
        return {"missing": ["measured_transfer"]}
    monthly = (
        sum(stats[k]["increase"] / stats[k]["measured_s"] for k in keys) * 30 * 86400
    )
    excess = max(0, monthly - rates["included_bytes"]) * rates["price_per_byte"]
    return {
        "projected_bytes_30d": round(monthly),
        "monthly_total": round(sum(rates[k] for k in FIXED) + excess, 6),
    }


def distribution(values):
    if not values:
        return None
    values = sorted(values)
    return dict(
        median=median(values),
        p95=values[math.ceil(0.95 * len(values)) - 1],
        peak=values[-1],
    )


def resources(rows):
    deltas = {k: dict(increase=0, resets=0, measured_s=0) for k in COUNTERS}
    cpu = []
    disk_change = disk_time = 0
    series = {
        k: []
        for k in (
            "memory_bytes",
            "connections",
            "disk_available_bytes",
            "disk_used_bytes",
        )
    }
    window = []
    prev = None
    for row in rows:
        metrics = row["metrics"]
        for k, v in series.items():
            if k in metrics:
                v.append(metrics[k])
        linked = prev is not None and consecutive(prev, row)
        if not linked:
            window = []
        if prev is not None:
            before = prev["metrics"]
            dt = row["at"] - prev["at"]
            for k, stats in deltas.items():
                if k not in before or k not in metrics:
                    continue
                change = metrics[k] - before[k]
                if change < 0:
                    stats["resets"] += 1
                elif linked:
                    stats["increase"] += change
                    stats["measured_s"] += dt
            if linked and all("disk_used_bytes" in m for m in (before, metrics)):
                disk_change += metrics["disk_used_bytes"] - before["disk_used_bytes"]
                disk_time += dt
        value = metrics.get("cpu_seconds_total")
        if value is None or (window and value < window[-1][1]):
            window = []
        if value is not None:
            window.append((row["at"], value))
            window = window[-11:]
            if len(window) == 11:
                cpu.append(100 * (value - window[0][1]) / (row["at"] - window[0][0]))
        prev = row
    return dict(
        counters=deltas,
        cpu_5m_pct=distribution(cpu),
        memory_bytes=distribution(series["memory_bytes"]),
        connections=distribution(series["connections"]),
        minimum_free_bytes=min(series["disk_available_bytes"], default=None),
        peak_used_bytes=max(series["disk_used_bytes"], default=None),
        disk_bytes_per_day=round(disk_change * 86400 / disk_time, 2)
        if disk_time
        else None,
        disk_measured_s=disk_time,
    )


def availability(states):
    outages = []
    current = 0
    up = down = 0
    for state in states:
        if state is False:
            down += 1
            current += STEP
        else:
            if current:
                outages.append(current)
                current = 0
            if state is True:
                up += 1
    if current:
        outages.append(current)
    total = up + down
    return dict(
        observed_s=total * STEP,
        unknown_s=(len(states) - total) * STEP,
        coverage=total / len(states) if states else None,
        uptime_observed=up / total if total else None,
        down_s=down * STEP,
        outages=len(outages),
        longest_outage_s=max(outages, default=0),
        outage_s=distribution(outages),
    )


def readiness(row):
    if not row:
        return None
    m = row["metrics"]
    if m.get("service_active") == 0:
        return False
    if "connections" not in m or "service_active" not in m:
        return None
    return neighboring(row)


def summary(grid):
    rows = [r for r in grid if r]
    out = resources(rows)
    out["samples"] = len(rows)
    out["max_backup_age_s"] = max(
        (r["backup_age_s"] for r in rows if "backup_age_s" in r), default=None
    )
    out["revisions"] = {
        rev: {
            "sha256": digest,
            "observations": sum(r.get("sha256") == digest for r in rows),
        }
        for rev, digest in MANIFEST["revisions"].items()
        if any(r.get("sha256") == digest for r in rows)
    }
    out["releases"] = sorted(
        {r["metrics"]["release"] for r in rows if "release" in r["metrics"]}
    )[:16]
    out["missing_slots"] = len(grid) - len(rows)
    out["peer"] = availability([readiness(r) for r in grid])
    for key in ("application", "tunnel", "service", "identity"):
        states = [r["checks"].get(key) if r else None for r in grid]
        out[key] = availability([{"ok": True, "failed": False}.get(s) for s in states])
        out[key]["skipped_s"] = states.count("skipped") * STEP
    return out


def recovery(grid):
    """Emit only bounded summaries. A gap censors recovery."""
    episodes = 0
    latencies = []
    down = None
    longest = 0
    prev = None
    for r, duration in zip(grid, streaks(grid)):
        longest = max(longest, duration)
        ready = readiness(r)
        if ready is None or (prev is not None and not consecutive(prev, r)):
            down = None
        if ready is False and down is None:
            down = r["at"]
            episodes += 1
        if down is not None and duration >= 1800:
            latencies.append(r["at"] - down)
            down = None
        prev = r
    return dict(
        longest_neighbor_s=longest,
        recovery_s=distribution(latencies),
        recovered=len(latencies),
        unconfirmed=episodes - len(latencies),
    )


def report(meta, rows, marks, rates):
    n = meta["elapsed_s"] // STEP
    indexed = {r["slot"]: r for r in rows}
    grid = [indexed.get(i) for i in range(n)]
    total = summary(grid)
    result = dict(meta, total=total, phases={}, disruptions=[], **recovery(grid))
    result["cost"] = costs(rates, total["counters"])
    result["partial_s"] = meta["elapsed_s"] % STEP
    result["gap_count"] = sum(
        r is None and (not i or grid[i - 1] is not None) for i, r in enumerate(grid)
    )
    begin = 0
    for name, hours in PHASES:
        end = hours * 3600 // STEP
        if begin < n:
            result["phases"][name] = dict(
                summary(grid[begin:end]), planned_s=(end - begin) * STEP
            )
        begin = end
    for i, (at, event) in enumerate(marks):
        until = marks[i + 1][0] if i + 1 < len(marks) else math.inf
        if event == "end":
            result["disruptions"].append(dict(at=utc(at), event=event))
            continue
        window = [r for r in grid if r and at < r["at"] < until]
        first = next((r["at"] - at for r in window if neighboring(r)), None)
        sustained = next(
            (
                r["at"] - at
                for r, duration in zip(window, streaks(window))
                if duration >= 1800
            ),
            None,
        )
        result["disruptions"].append(
            dict(
                at=utc(at),
                event=event,
                first_observed_neighbor_s=first,
                sustained_observed_s=sustained,
            )
        )
    return result
