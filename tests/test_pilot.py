import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pilot_probe as probe
import pilot_report as stats
import pilot_store as store

NOW = 1800000000
SECRET = "NEVER_PERSIST_ME"
ROUTE = "/v1/contract/web/" + "1" * 32 + "/news/flood-1.html"


def point(i, neighbors=4, run=1):
    m = dict(
        service_active=1,
        diagnostics_up=1,
        connections=neighbors,
        restarts_total=0,
        cpu_seconds_total=i * 3,
        rx_bytes_total=i * 300,
        tx_bytes_total=i * 30,
        memory_bytes=100 + i,
        disk_available_bytes=1000 - i,
        disk_used_bytes=i,
    )
    return dict(
        slot=i,
        run=run,
        at=NOW + 30 * i,
        metrics=m,
        checks=dict.fromkeys(probe.CHECKS, "ok"),
    )


class Pilot(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.tmp)
        self.config = self.path / "config.json"

    def db(self):
        mask = os.umask(0o077)
        try:
            db = store.database(self.path, "start")
        finally:
            os.umask(mask)
        self.addCleanup(db.close)
        return db

    def test_offline_no_calls_and_unknown_network(self):
        c = dict(
            identity_file=str(self.path / "none"),
            api_port=7509,
            destination=ROUTE,
            expected="B",
            metrics_port=9100,
        )
        with (
            patch.object(probe, "get", side_effect=TimeoutError) as http,
            patch.object(probe.subprocess, "check_output") as ssh,
        ):
            row = probe.sample(c, False)
            self.assertEqual(probe.doctor(row, [])["status"], "skipped")
            http.assert_not_called()
            ssh.assert_not_called()
            checks = probe.sample(c, True)["checks"]
            self.assertEqual(checks["identity"], "unknown")
            self.assertEqual(checks["service"], "unknown")
            self.assertEqual(checks["tunnel"], "failed")
            self.assertEqual(checks["application"], "failed")

    def test_stale_wrong_dashboard_and_exact_destination(self):
        a = (probe.SITE / "a" / probe.MANIFEST["path"]).read_bytes()
        c = dict(api_port=17509, destination=ROUTE, expected="B")
        with patch.object(probe, "get", return_value=a) as http:
            result = probe.read_app(c)
            http.assert_called_once_with(17509, ROUTE)
            self.assertEqual(result["revision"], "A")
            self.assertEqual(result["application"], "failed")
        self.assertIsNone(probe.observe(b"dashboard", "A")["sha256"])
        for invalid in (
            "/",
            ROUTE + "?secret",
            ROUTE + "/../x",
            "http://secret.invalid",
        ):
            self.config.write_text(json.dumps(dict(c, destination=invalid)))
            with self.assertRaises(ValueError):
                probe.configuration(self.config)

    def test_metrics_allowlist_staleness_and_diagnostics(self):
        text = f"""everyware_service_active 1
everyware_diagnostics_up 0
everyware_connections 12
everyware_cpu_seconds_total 2.75
everyware_disk_available_bytes 2
everyware_sample_timestamp_seconds {NOW}
everyware_api{{id="{SECRET}"}} 4
{SECRET} 5
"""
        parsed = probe.parse_metrics(text.encode(), NOW)
        self.assertNotIn("connections", parsed)
        self.assertNotIn(SECRET, json.dumps(parsed))
        for extra, age in (
            ("", 100),
            ("everyware_memory_bytes -9", 0),
            ("everyware_cpu_seconds_total nan", 0),
            ("everyware_service_active 1", 0),
        ):
            with self.assertRaises(ValueError):
                probe.parse_metrics((text + extra).encode(), NOW + age)

    def test_identity_backup_and_thresholds(self):
        baseline = self.path / "trusted"
        baseline.write_text("a" * 64)
        backup = self.path / "cold.gpg"
        backup.write_text(SECRET)
        os.utime(backup, (NOW - 90000, NOW - 90000))
        c = dict(
            identity_file=str(baseline),
            backup_file=str(backup),
            max_backup_hours=24,
            metrics_port=9100,
        )
        raw = f"""everyware_sample_timestamp_seconds {NOW}
everyware_restarts_total 1
everyware_disk_available_bytes 400
everyware_diagnostics_up 1
everyware_connections 0
"""
        with (
            patch.object(probe.time, "time", return_value=NOW),
            patch.object(probe, "get", return_value=raw.encode()),
            patch.object(probe.subprocess, "check_output", return_value="b" * 64),
        ):
            row = probe.sample(c, True)
        self.assertEqual(row["checks"]["identity"], "failed")
        for key in ("backup", "restarts", "neighbors", "disk"):
            self.assertEqual(row["checks"][key], "degraded")
        self.assertNotIn("b" * 64, json.dumps(row))

    def test_continuity_and_recovery(self):
        rows = [point(i) for i in range(62)]
        rows[0] = point(0, 0)
        self.assertEqual(probe.neighbor_window(rows[:-1]), 1770)
        self.assertEqual(probe.neighbor_window(rows), 1800)
        self.assertEqual(stats.recovery(rows)["recovery_s"]["peak"], 1830)
        for change in ("restart", "gap", "clock", "process"):
            data = [point(i) for i in range(61)]
            if change == "restart":
                data[31]["metrics"]["restarts_total"] = 1
            elif change == "gap":
                del data[31]
            elif change == "clock":
                data[31]["at"] -= 60
            else:
                data[31]["run"] = 2
            self.assertLess(probe.neighbor_window(data), 1800)
            self.assertIsNone(stats.recovery(data)["recovery_s"])

    def test_observed_unknown_resets_and_privacy(self):
        rows = [point(0), point(1, 0), point(3, 0), point(4), point(5)]
        rows[3]["metrics"]["tx_bytes_total"] = 2
        rows[4]["metrics"].pop("connections")
        rows[4]["checks"]["application"] = "failed"
        rows[0]["junk"] = SECRET
        result = stats.report(dict(elapsed_s=185), rows, [(NOW, "failure")], {})
        self.assertNotIn(SECRET, json.dumps(result))
        self.assertEqual(result["gap_count"], 1)
        total = result["total"]
        self.assertEqual(total["peer"]["uptime_observed"], 0.5)
        self.assertEqual(total["peer"]["unknown_s"], 60)
        self.assertEqual(total["peer"]["outages"], 2)
        self.assertEqual(total["peer"]["longest_outage_s"], 30)
        self.assertEqual(total["application"]["uptime_observed"], 0.8)
        self.assertEqual(result["partial_s"], 5)
        self.assertEqual(
            total["counters"]["tx_bytes_total"],
            dict(increase=178, resets=1, measured_s=60),
        )
        self.assertEqual(result["disruptions"][0]["event"], "failure")

    def test_resources_and_supplied_rates(self):
        r = stats.resources([point(i) for i in range(11)])
        self.assertEqual(r["cpu_5m_pct"]["median"], 10)
        self.assertEqual(r["minimum_free_bytes"], 990)
        self.assertEqual(r["disk_bytes_per_day"], 2880)
        self.assertEqual(r["memory_bytes"]["peak"], 110)
        rates = dict.fromkeys(stats.FIXED, 0)
        rates.update(
            plan=10, included_bytes=100, price_per_byte=0.01, charge_ingress=False
        )
        c = r["counters"]
        self.assertEqual(stats.costs(rates, c)["monthly_total"], 25929)
        self.assertIn("missing", stats.costs({}, c))
        self.assertEqual(stats.costs(dict(rates, plan=None), c), {"missing": ["plan"]})
        self.assertIn("missing", stats.costs(rates, stats.resources([])["counters"]))
        rates["charge_ingress"] = True
        self.assertEqual(stats.costs(rates, c)["projected_bytes_30d"], 28512000)
        rates["plan"] = -1
        with self.assertRaises(ValueError):
            stats.costs(rates, c)

    def test_marked_recovery_requires_a_full_fresh_window(self):
        rows = [point(i) for i in range(62)]
        rows[0] = point(0, 0)
        meta = {"elapsed_s": 62 * 30}
        r = stats.report(meta, rows, [(NOW, "reboot")], {})
        self.assertEqual(r["disruptions"][0]["first_observed_neighbor_s"], 30)
        self.assertEqual(r["disruptions"][0]["sustained_observed_s"], 1830)
        del rows[21]
        self.assertIsNone(
            stats.report(meta, rows, [(NOW, "restore")], {})["disruptions"][0][
                "sustained_observed_s"
            ]
        )

    def test_idle_skips_both_application_and_dashboard(self):
        db = self.db()
        c = {
            "metrics_port": 9100,
            "api_port": 7509,
            "destination": ROUTE,
            "expected": "A",
        }
        store.begin(db, c, NOW)
        with (
            patch.object(store.time, "time", return_value=NOW + 3600),
            patch.object(probe, "get", side_effect=TimeoutError) as http,
        ):
            store.collect(self.path, db, c, True)
        http.assert_called_once_with(9100, "/metrics", timeout=14)
        self.assertEqual(store.rows(db)[0]["checks"]["application"], "skipped")

    def test_schedule_and_no_synthetic_coverage(self):
        self.assertEqual(store.phase(3600), "idle")
        self.assertEqual(store.phase(25 * 3600), "match1")
        self.assertEqual(store.phase(48 * 3600), "mixed")
        r = stats.report(dict(elapsed_s=store.WEEK), [], [], {})
        self.assertEqual(r["total"]["peer"]["unknown_s"], store.WEEK)
        self.assertIsNone(r["total"]["peer"]["uptime_observed"])
        self.assertEqual(r["phases"]["mixed"]["planned_s"], 72 * 3600)
        self.assertEqual(sum(p["planned_s"] for p in r["phases"].values()), store.WEEK)

    def test_resume_clock_stop_and_redaction(self):
        db = self.db()
        c = {"metrics_port": 9100, "identity_file": "/" + SECRET}
        with (
            patch.object(store.time, "time", return_value=NOW),
            patch.object(probe, "get", side_effect=TimeoutError),
        ):
            store.collect(self.path, db, c, True)
        with (
            patch.object(store.time, "time", return_value=NOW + 90),
            patch.object(probe, "get", side_effect=TimeoutError),
        ):
            store.collect(self.path, db, c, True)
        self.assertEqual([r["slot"] for r in store.rows(db)], [0, 3])
        self.assertEqual(store.state(db)["run"], 2)
        self.assertNotIn(
            SECRET, (self.path / "pilot.sqlite").read_bytes().decode(errors="ignore")
        )
        with self.assertRaises(ValueError):
            store.begin(db, c, NOW)
        with self.assertRaises(ValueError):
            store.begin(db, {}, NOW + 95)
        with self.assertRaises(ValueError):
            store.begin(db, c, NOW + store.WEEK)
        s = store.begin(db, c, NOW + 100)
        store.mark(db, "restore", NOW + 101)
        with (
            patch.object(store.time, "time", side_effect=[NOW + 100, NOW + 300]),
            self.assertRaises(ValueError),
        ):
            store.loop(db, c, s, False)
        self.assertEqual(store.state(db)["clocks"], 1)
        self.assertTrue(store.clock_changed(-10, 1))
        db.execute("UPDATE pilot SET stop=1")
        store.loop(db, c, s, False)
        self.assertEqual(len(store.rows(db)), 2)

    def test_fail_closed_missing_and_insecure_state(self):
        with self.assertRaises(sqlite3.Error):
            store.database(self.path, "status")
        self.path.chmod(0o755)
        with self.assertRaises(ValueError):
            store.database(self.path, "start")
