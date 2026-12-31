import base64
import fcntl
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import provision
import provision_core as core
import systemd_peer
from providers import digitalocean as ocean

HOST = "1.1.1.1"
LOGIN = ["--host", HOST, "--user", "alice"]
KEY = base64.b64encode(bytes(range(51))).decode()
PIN = core.key_fingerprint(KEY)


class Provision(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.home / "everyware"
        self.state = self.config / "self-host/state.json"
        self.path = self.home / "bin"
        self.path.mkdir()
        self.cli = ROOT / "scripts/everyware"
        self.key = self.home / "operator"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", self.key], check=True)
        self.env = dict(HOME=str(self.home), XDG_CONFIG_HOME=str(self.home),
                        PATH=f"{self.path}:{os.environ['PATH']}")
        self.stub("ssh-keyscan", f"echo '{HOST} ssh-ed25519 {KEY}'")
        self.stub("ssh", """echo "$@" >> "$HOME/calls"
case "$*" in
  *'/bin/bash -s'*) cat > "$HOME/deploy" ;;
  *'systemctl is-active'*) exit 0 ;;
  *) exit 99 ;;
esac""")
        self.options = [*LOGIN, "--identity", str(self.key), "--fingerprint", PIN, "--confirm", "provision-" + HOST]

    def stub(self, name, body):
        exe = self.path / name
        exe.write_text("#!/bin/sh\n" + body + "\n")
        exe.chmod(0o755)

    def invoke(self, *args):
        return subprocess.run([self.cli, *args], input="", text=True, capture_output=True,
                              env=self.env, cwd=self.home, timeout=10)

    def test_offline_and_fail_closed(self):
        for args in (LOGIN, ["--provider", "digitalocean", "--region", "ams3"]):
            result = self.invoke("provision", *args, "--plan")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Confirmation", result.stdout)
        for args in (["--host", "127.0.0.1"], [*LOGIN, "--user", "bad;id"],
                     ["--provider", "digitalocean", "--region", "bad/"], LOGIN,
                     [*LOGIN, "--confirm", "different"]):
            self.assertNotEqual(self.invoke("provision", *args).returncode, 0)
        self.assertFalse(self.config.exists())
        self.assertFalse((self.home / "calls").exists())

    def test_status_is_offline_and_read_only(self):
        result = self.invoke("provision", "status", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["phase"], "not-started")
        self.assertFalse(self.config.exists())
        self.state.parent.mkdir(parents=True)
        record = dict(phase="creating", provider="digitalocean", identity=str(self.key),
                      ip=HOST, manager=KEY, context="private-account")
        self.state.write_text(json.dumps(record))
        with self.state.with_name("lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = self.invoke("provision", "status", "--json")
            self.assertTrue(json.loads(result.stdout)["running"])
        result = self.invoke("provision", "status")
        self.assertIn("Inspect provider", result.stdout)
        for value in (str(self.key), HOST, KEY, "private-account"):
            self.assertNotIn(value, result.stdout)
        self.assertEqual(self.state.read_text(), json.dumps(record))
        self.assertFalse((self.home / "calls").exists())
        self.state.write_text("invalid")
        self.assertNotEqual(self.invoke("provision", "status").returncode, 0)

    def test_keyscan_banner_comments_still_require_one_matching_key(self):
        line = f"{HOST} ssh-ed25519 {KEY}"
        banner = f"# {HOST}:22 SSH-2.0-OpenSSH_9.6p1\n"
        with patch.object(core.subprocess, "check_output", return_value=banner + "\n" + banner + line):
            self.assertEqual(core.fingerprint(HOST, PIN), KEY)
            with self.assertRaisesRegex(SystemExit, "mismatch"):
                core.fingerprint(HOST, "SHA256:" + "Z" * 43)
        for output in ("", line + "\n" + line, line.replace(HOST, "8.8.8.8"), line + " extra"):
            with self.subTest(output=output), patch.object(
                    core.subprocess, "check_output", return_value=banner + output):
                with self.assertRaisesRegex(SystemExit, "Expected one Ed25519 key"):
                    core.fingerprint(HOST, PIN)

    def test_bad_pin_prevents_install_and_setup(self):
        result = self.invoke("provision", *self.options, "--fingerprint", "SHA256:" + "X"*43)
        self.assertIn("mismatch", result.stderr)
        self.assertIn("fingerprint", self.invoke("provision", "status").stdout)
        self.assertFalse((self.home / "calls").exists())
        self.assertNotEqual(self.invoke("setup").returncode, 0)
        self.assertFalse((self.config / "config.json").exists())

    def test_readiness_requires_stable_service_and_dashboard(self):
        # Simulate a failure 20 seconds after the first healthy response.
        self.stub("sleep", 'echo "$1" >> delays')
        self.stub("systemctl", """
case "$1" in
  show) if [ "$failure" = restart ] && [ "$(wc -l < delays)" -ge 4 ]; then
            echo second
        else
            echo first
        fi ;;
  is-active) if [ "$failure" = flap ]; then [ "$(wc -l < delays)" -ne 4 ]; else
             [ "$failure" != inactive ] || [ "$(wc -l < delays)" -lt 4 ]; fi ;;
  *) exit 99 ;;
esac""")
        self.stub("curl", '[ "$failure" != dashboard ] || [ "$(wc -l < delays)" -lt 4 ]')
        delays = self.home / "delays"
        for failure in ("", "restart", "inactive", "dashboard", "flap"):
            with self.subTest(failure=failure):
                delays.write_text("")
                result = subprocess.run(["sh", "-c", systemd_peer.HEALTH], cwd=self.home,
                                        env=dict(self.env, failure=failure), timeout=5)
                self.assertEqual(result.returncode, 1 if failure else 0)
                self.assertEqual(delays.read_text().split(), ["5"] * (4 if failure else 6))

    def test_readiness_bounds_startup_wait(self):
        self.stub("sleep", 'echo "$1" >> delays')
        self.stub("systemctl", 'if [ "$1" = show ]; then echo first; fi')
        self.stub("curl", '[ "$(wc -l < delays)" -ge "$startup" ]')
        delays = self.home / "delays"
        for startup in (2, 12):
            with self.subTest(startup=startup):
                delays.write_text("")
                result = subprocess.run(["sh", "-c", systemd_peer.HEALTH], cwd=self.home,
                                        env=dict(self.env, startup=str(startup)), timeout=5)
                self.assertEqual(result.returncode, 0 if startup == 2 else 1)
                expected = ["3"] * 2 + ["5"] * 6 if startup == 2 else ["3"] * 11
                self.assertEqual(delays.read_text().split(), expected)

    def test_failed_readiness_resumes_without_reinstall(self):
        self.cli = self.home / "everyware-bin"
        subprocess.run([sys.executable, ROOT / "scripts/package.py", self.cli], check=True)
        self.stub("ssh", """case "$*" in
  *'/bin/bash -s'*) cat > "$HOME/deploy" ;;
  *'systemctl is-active'*) test -f "$HOME/healthy" ;;
  *) exit 99 ;;
esac""")
        result = self.invoke("provision", *self.options)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("journalctl", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(json.loads(self.state.read_text())["phase"], "configured")
        self.assertNotEqual(self.invoke("setup").returncode, 0)
        (self.home / "deploy").write_text("installed")
        (self.home / "healthy").touch()
        result = self.invoke("provision", *self.options)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / "deploy").read_text(), "installed")
        self.assertEqual(json.loads(self.state.read_text())["phase"], "ready")

    def test_packaged_existing_vps_and_handoff(self):
        self.cli = self.home / "everyware-bin"
        subprocess.run([sys.executable, ROOT / "scripts/package.py", self.cli], check=True)
        with zipfile.ZipFile(self.cli) as bundle:
            self.assertNotIn("hosts/local/default.nix", bundle.namelist())
            self.assertIn("scripts/providers/digitalocean.py", bundle.namelist())
        result = self.invoke("provision", *self.options)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        self.assertIn("Run everyware setup", self.invoke("provision", "status").stdout)
        script = (self.home / "deploy").read_text()
        subprocess.run(["bash", "-n"], input=script, text=True, check=True)
        self.assertIn("--network-address " + HOST, script)
        self.assertIn("--ws-api-address 127.0.0.1", script)
        self.assertIn(systemd_peer.DIGEST, (ROOT / "flake.nix").read_text())
        self.assertNotIn("PRIVATE KEY", script)
        calls = (self.home / "calls").read_text()
        self.assertIn("StrictHostKeyChecking=yes", calls)
        self.assertIn("alice@" + HOST, calls)
        self.assertEqual(self.invoke("provision", *self.options).returncode, 0)
        self.assertEqual((self.home / "calls").read_text(), calls)
        self.assertEqual(self.invoke("setup").returncode, 0)
        profile = json.loads((self.config / "config.json").read_text())
        self.assertEqual(profile, dict(host=HOST, user="alice", identity=str(self.key), pinned=True))
        self.assertEqual((self.config / "known_hosts").read_text(), f"{HOST} ssh-ed25519 {KEY}\n")
        self.assertEqual(self.invoke("doctor").returncode, 0)
        status = json.loads(self.invoke("provision", "status", "--json").stdout)
        self.assertEqual(status["phase"], "ready")
        self.assertIn("connect --check", status["next"])
        self.assertNotEqual(self.invoke("provision", *self.options).returncode, 0)

    def test_new_provider_is_discovered_and_ambiguous_create_stops(self):
        folder = self.home / "providers"
        folder.mkdir()
        (folder / "sample.py").write_text("""
from provision_core import Plan
def plan(args):
    return Plan("Example", {"name": "sample"})
def acquire(job):
    raise TimeoutError("ambiguous create")
""")
        with patch.object(provision.providers, "__path__", [str(folder)]):
            modules = provision.discover()
            args, provider = provision.parse(["--provider", "sample", "--identity", str(self.key)], modules)
            path = self.home / "test.json"
            with self.assertRaises(TimeoutError):
                provision.execute(args, provider, provider.plan(args), path)
            with self.assertRaisesRegex(SystemExit, "interrupted"):
                provision.execute(args, provider, provider.plan(args), path)

    def test_digitalocean_self_host_does_not_open_public_ssh(self):
        pub = self.home / "manager.pub"
        pub.write_text(base64.b64encode(bytes(range(32))).decode())
        env = dict(DO_CONTEXT="test", DO_ADMIN_IP="8.8.8.8", DO_IMAGE_ID="22", DO_KEY_ID="33")
        args = ["--provider", "digitalocean", "--region", "ams3", "--identity", str(self.key),
                "--manager", str(pub), "--confirm", "provision-everyware-node", "--fingerprint", PIN]
        admin = self.key.with_suffix(".pub").read_text()
        actions = []
        lib = ocean.control
        rules = {lib.WG, ("tcp", "22", "8.8.8.8/32")}

        def change(action, **kwargs):
            actions.append(action)
            if action == "create":
                kwargs["created"]("44")
            if action == "open-peer":
                self.assertTrue(kwargs["restricted_ssh"])
                rules.add(lib.PEER)

        def remote(record, command, data=b"", timeout=45):
            if "systemd-creds" in command:
                return pub.read_text()
            if "nixos-rebuild test" in command:
                with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                    config = archive.extractfile("hosts/local/default.nix").read().decode()
                    self.assertIn('customerId', config)
                    self.assertIn('null', config)
                    self.assertNotIn(str(self.key), config)
                return "/var/tmp/everyware.12345678"
            if command == lib.HEALTH:
                return pub.read_text() + "\neveryware_connections 1"
            return ""

        self.stub("doctl", "exit 98")
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        with patch.dict(os.environ, {**self.env, **env}), patch.object(ocean.do, "main", side_effect=change), \
             patch.object(ocean.do, "cli", return_value=dict(public_key=admin)), \
             patch.multiple(lib, remote=remote, wait_for_firewall=lambda *a: dict(id="firewall"),
                        check_target=lambda r: (HOST, rules.copy())):
            self.assertEqual(provision.main(args, self.config), 0)
            self.assertEqual(provision.main(args, self.config), 0)
        self.assertEqual(actions, ["preflight", "prepare", "create", "open-peer"])
        self.assertEqual(self.invoke("setup").returncode, 0)
        self.assertEqual(json.loads((self.config / "config.json").read_text())["user"], "operator")
