"""Short synthetic walkthrough, only a temporary loopback HTTP server."""

import json
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "examples/placeville"
ROUTE = "/v1/contract/web/" + "1" * 32 + "/news/flood-1.html"


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/metrics":
            data = f"""everyware_sample_timestamp_seconds {int(time.time())}
everyware_connections 2
everyware_diagnostics_up 1
everyware_service_active 1
everyware_restarts_total 0
everyware_disk_available_bytes 40000000000
everyware_cpu_seconds_total 123
everyware_memory_bytes 12345678
everyware_disk_used_bytes 9000000000
everyware_tx_bytes_total 4000
everyware_rx_bytes_total 5000
private_detail{{endpoint="secret.invalid"}} 1
""".encode()
        elif self.path == ROUTE:
            data = (SITE / self.server.revision / "news/flood-1.html").read_bytes()
        elif self.path == "/":
            data = b"dashboard only"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def smoke(two_samples=False):
    with (
        tempfile.TemporaryDirectory() as tmp,
        HTTPServer(("127.0.0.1", 0), Fixture) as server,
    ):
        server.revision = "a"
        Thread(target=server.serve_forever, daemon=True).start()
        path = Path(tmp)
        config = path / "config.json"
        state = path / "state"
        c = dict(
            api_port=server.server_port,
            metrics_port=server.server_port,
            destination=ROUTE,
            expected="A",
        )
        config.write_text(json.dumps(c))
        opts = ["--config", config, "--network"]
        folder = ["--state", state]

        def cli(*args, code=0):
            out = subprocess.run(
                [ROOT / "scripts/pilot", *args, "--json"],
                capture_output=True,
                timeout=10,
            )
            assert out.returncode == code, (args, out.stderr)
            assert b"secret.invalid" not in out.stdout
            return json.loads(out.stdout)

        for rev in ("A", "B"):
            assert cli("fixture", rev)["revision"] == rev
        assert cli("doctor", "--config", config, code=1)["status"] == "skipped"
        assert cli("doctor", *opts, code=1)["checks"]["neighbors"] == "unknown"
        receipt = path / "receipt.json"
        assert cli("read", *opts, "--receipt", receipt)["revision"] == "A"
        assert json.loads(receipt.read_text())["destination"] == ROUTE
        assert receipt.stat().st_mode & 0o777 == 0o600
        server.revision = "b"
        assert cli("read", *opts, code=3)["revision"] == "B"
        c["expected"] = "B"
        config.write_text(json.dumps(c))
        assert cli("read", *opts)["revision"] == "B"
        if two_samples:
            with subprocess.Popen(
                [ROOT / "scripts/pilot", "start", *folder, *opts],
                stdout=subprocess.DEVNULL,
            ) as p:
                try:
                    time.sleep(2)
                    cli("mark", "reconnect", *folder)
                    time.sleep(30)
                    cli("mark", "end", *folder)
                    cli("stop", *folder)
                    assert p.wait(5) == 0
                finally:
                    if p.poll() is None:
                        p.terminate()
                        p.wait()
        else:
            cli("start", *folder, *opts, "--once")
        assert cli("status", *folder)["status"] == "stopped"
        result = cli("report", *folder)
        if two_samples:
            assert result["total"]["application"]["observed_s"] >= 30
        raw = (state / "pilot.sqlite").read_bytes()
        for secret in (b"secret.invalid", b"127.0.0.1", ROUTE.encode(), b"bridge is"):
            assert secret not in raw
        server.shutdown()
        print(
            "Synthetic loopback smoke passed. A, mismatch, B, stop and report.",
            result["total"]["samples"],
            "completed slots.",
        )


if __name__ == "__main__":
    smoke("--two-samples" in sys.argv)
