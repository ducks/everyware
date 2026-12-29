import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

CLI = Path(__file__).resolve().parents[1] / "scripts/everyware"


class Connect(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.identity = self.home / "test identity"
        self.identity.touch()
        self.ssh = self.home / "ssh"
        self.ssh.write_text("""#!/bin/sh
printf '%s\\n' "$@" > "$HOME/args"
exit 255
""")
        self.ssh.chmod(0o700)

    def invoke(self, *options, action="connect", input=""):
        return subprocess.run([CLI, action, *options], input=input, text=True, capture_output=True,
                              env={"HOME": str(self.home), "PATH": f"{self.home}:{os.environ['PATH']}"},
                              timeout=5)

    def test_invalid_inputs_do_not_launch_ssh(self):
        for value in ["0", "22", "65536", "-L", "0.0.0.0:7509"]:
            self.assertEqual(self.invoke("--port", value).returncode, 2)
        self.assertIn("everyware setup", self.invoke().stderr)
        self.assertIn("terminal", self.invoke(action="setup").stderr)
        self.assertIn("invalid invitation", self.invoke("--batch", action="setup", input="invalid").stderr)
        self.assertFalse((self.home / "args").exists())

    def test_version_and_doctor_are_offline(self):
        version = self.invoke(action="--version")
        self.assertRegex(version.stdout, r"^everyware \d{8}(?:\.[A-Za-z0-9]+)*\n$")
        result = self.invoke(action="doctor")
        self.assertEqual(result.returncode, 1)
        self.assertIn("everyware setup", result.stdout)
        self.assertFalse((self.home / ".config").exists())
        profile = self.configure()
        result = self.invoke("ssh", action="doctor")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("everyware connect --check", result.stdout)
        for private in [str(self.home), "192.0.2.40", "admin"]:
            self.assertNotIn(private, result.stdout)
        self.assertEqual(self.invoke("everyware-missing-test-app", action="doctor").returncode, 1)
        profile.write_text(profile.read_text().replace("false", "true"))
        result = self.invoke(action="doctor")
        self.assertIn("fingerprint", result.stdout)
        self.assertNotIn("OK  Saved peer", result.stdout)
        (profile.parent / "known_hosts").touch()
        self.assertEqual(self.invoke(action="doctor").returncode, 1)
        profile.write_text("invalid")
        self.assertEqual(self.invoke(action="doctor").returncode, 1)
        self.assertFalse((self.home / "args").exists())

    def configure(self):
        result = self.invoke("--host", "192.0.2.40", "--user", "admin",
                             "--identity", self.identity, action="setup")
        self.assertEqual(result.returncode, 0, result.stderr)
        profile = self.home / ".config/everyware/config.json"
        self.assertEqual(profile.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.home / "args").exists())
        return profile

    def test_profile_cannot_be_overwritten_or_partially_redirected(self):
        profile = self.configure()
        original = profile.read_bytes()
        self.assertIn("already exists", self.invoke(action="setup").stderr)
        self.assertEqual(profile.read_bytes(), original)
        for flags in [("--host", "192.0.2.9"), ("--user", "another"), ("--customer", "demo")]:
            self.assertEqual(self.invoke(*flags).returncode, 2)
        profile.write_text("{}")
        self.assertEqual(self.invoke().returncode, 2)
        self.assertFalse((self.home / "args").exists())

    def test_fail_closed_and_local_only(self):
        self.configure()
        result = self.invoke()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Connected", result.stdout)
        args = (self.home / "args").read_text().splitlines()
        self.assertEqual(args[-1], "admin@192.0.2.40")
        self.assertEqual(args.count("-L"), 1)
        self.assertIn("127.0.0.1:7509:127.0.0.1:7509", args)
        self.assertNotIn("9100", " ".join(args))
        for expected in ("StrictHostKeyChecking=yes", "BatchMode=yes",
                         "ExitOnForwardFailure=yes", "-N", "-a", str(self.identity)):
            self.assertIn(expected, args)

    def test_wireguard_pins_same_host(self):
        self.configure()
        self.invoke("--wireguard", "--port", "17509", "--identity", self.identity)
        args = (self.home / "args").read_text().splitlines()
        self.assertIn("HostKeyAlias=192.0.2.40", args)
        self.assertIn("127.0.0.1:17509:127.0.0.1:7509", args)
        self.assertEqual(args[-3:], ["-p", "17722", "admin@127.0.0.1"])

    def app_tunnel(self, status=200):
        self.configure()

        class Dashboard(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response_only(status)
                self.end_headers()

        server = self.enterContext(HTTPServer(("127.0.0.1", 0), Dashboard))
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        self.addCleanup(server.shutdown)
        thread.start()
        self.ssh.write_text('#!/bin/sh\necho $$ > "$HOME/pid"\necho ready\nexec sleep 20\n')
        return str(server.server_port)

    def assert_tunnel_closed(self):
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.home / "pid").read_text()), 0)

    def test_launch_forwards_arguments_stdio_and_status(self):
        port = self.app_tunnel()
        flags = ["--port", "22", "--help", "two words", "$(exit 1)", "--", ""]
        result = self.invoke("--port", port, sys.executable, "-c",
                             "import os, sys; print(os.environ['EVERYWARE_URL'], input(), sys.argv[1:]); sys.exit(7)",
                             *flags, input="hello\n")
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(result.stdout, f"http://127.0.0.1:{port}/ hello {flags!r}\n")
        self.assert_tunnel_closed()

    def test_check_verifies_dashboard_then_closes(self):
        self.assertEqual(self.invoke("--check", "ssh").returncode, 2)
        port = self.app_tunnel()
        result = self.invoke("--port", port, "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Dashboard responded", result.stdout)
        self.assert_tunnel_closed()

    def test_dashboard_failure_prevents_launch(self):
        port = self.app_tunnel(503)
        result = self.invoke("--port", port, "touch", self.home / "started")
        self.assertIn("HTTP 503", result.stderr)
        self.assertFalse((self.home / "started").exists())
        self.assert_tunnel_closed()

    def test_missing_app_closes_tunnel(self):
        port = self.app_tunnel()
        result = self.invoke("--port", port, "--", self.home / "missing-app")
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing-app", result.stderr)
        self.assert_tunnel_closed()

    def test_reconnect_preserves_app_and_exit_code(self):
        port = self.app_tunnel()
        result = self.invoke("--port", port, "sh", "-c",
                             'echo started; old=$(cat "$HOME/pid"); kill "$old"; '
                             'while [ "$(cat "$HOME/pid")" = "$old" ]; do sleep .05; done; '
                             'sleep .2; exit 9')
        self.assertEqual(result.returncode, 9, result.stderr)
        self.assertEqual(result.stdout, "started\n")
        self.assertIn("Reconnected", result.stderr)
        self.assert_tunnel_closed()

    def test_exit_during_backoff(self):
        port = self.app_tunnel()
        result = self.invoke("--port", port, "sh", "-c",
                             'kill "$(cat "$HOME/pid")"; sleep .4; exit 8')
        self.assertEqual(result.returncode, 8)
        self.assertNotIn("Reconnected", result.stderr)
        self.assert_tunnel_closed()

    def test_revoked_access_stops_retrying(self):
        port = self.app_tunnel()
        self.ssh.write_text('#!/bin/sh\nif test -f "$HOME/pid"; then echo "Permission denied" >&2; exit 255; fi\n'
                            'echo $$ > "$HOME/pid"\necho ready\nsleep .3\nexit 255\n')
        result = self.invoke("--port", port)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("Reconnect refused", result.stderr)
        self.assertEqual(result.stderr.count("Reconnecting"), 1)

    def test_lost_tunnel_stops_app(self):
        port = self.app_tunnel()
        result = self.invoke("--no-reconnect", "--port", port, "sh", "-c",
                             'echo $$ > "$HOME/app"; kill "$(cat "$HOME/pid")"; exec sleep 20')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("SSH disconnected", result.stderr)
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.home / "app").read_text()), 0)

    def test_ready_then_ctrl_c_reaps_ssh(self):
        import runpy
        from types import SimpleNamespace
        from unittest.mock import patch

        cli = runpy.run_path(str(CLI))
        args = SimpleNamespace(port=7509, identity=self.identity, wireguard=False, pinned=False,
                               user="admin", host="192.0.2.1", app=[], check=False)
        self.ssh.write_text("#!/bin/sh\necho ready\nexec sleep 20\n")
        children = []
        real_popen = subprocess.Popen

        def launch(*args, **kwargs):
            child = real_popen(*args, **kwargs)
            children.append(child)
            return child

        with patch.dict(os.environ, PATH=f"{self.home}:{os.environ['PATH']}"), \
             patch("subprocess.Popen", side_effect=launch), \
             patch("http.client.HTTPConnection") as http, patch("builtins.print") as output:
            http.return_value.getresponse.return_value.status = 200
            output.side_effect = KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                cli["connect"](args)
            http.assert_called_once_with("127.0.0.1", 7509, timeout=10)
            self.assertIn("Connected", output.call_args_list[0].args[0])
            self.assertIsNotNone(children[0].returncode)

    def test_customer_requires_distinct_destination_and_key(self):
        for options in [
            ["--customer", "demo"], ["--host", "192.0.2.1"],
            ["--customer", "demo", "--host", "-oProxyCommand=true"],
            ["--customer", "../operator", "--host", "192.0.2.1"],
            ["--customer", "demo", "--host", "192.0.2.1", "--wireguard"],
        ]:
            self.assertEqual(self.invoke(*options).returncode, 2)
        identity = self.home / ".ssh/everyware-demo"
        identity.parent.mkdir()
        (identity.parent / "id_ed25519").touch()
        self.assertIn("no SSH identity", self.invoke("--customer", "demo", "--host", "192.0.2.1").stderr)
        self.assertFalse((self.home / "args").exists())
        identity.touch()
        self.invoke("--customer", "demo", "--host", "192.0.2.1")
        args = (self.home / "args").read_text().splitlines()
        self.assertEqual(args[-1], "ew-demo@192.0.2.1")
        self.assertIn(str(identity), args)
        self.assertNotIn("operator", " ".join(args))
