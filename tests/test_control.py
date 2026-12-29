import base64
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
cli = runpy.run_path(str(ROOT / "scripts/control"))
control = cli["run"].__globals__
do = cli["do"]


class Control(unittest.TestCase):
    def setUp(self):
        self.state = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.record = self.state / "demo.json"
        self.enterContext(patch.dict(os.environ, dict(DO_CONTEXT="lab", DO_IMAGE_ID="22",
                                                     DO_KEY_ID="33", DO_ADMIN_IP="8.8.8.8")))
        self.enterContext(patch("builtins.print"))
        self.provider = self.enterContext(patch.object(do, "main", side_effect=self.provider_action))
        self.fw = dict(id="test-firewall", name="ew-demo", tags=["ew-demo"], status="succeeded")
        self.enterContext(patch("time.sleep"))
        self.rules = {cli["WG"], ("tcp", "22", "8.8.8.8/32")}
        self.enterContext(patch.object(do, "firewall", return_value=self.fw))
        self.enterContext(patch.object(do, "rules", side_effect=lambda _: self.rules.copy()))
        self.enterContext(patch.object(do, "existing", return_value=dict(
            image=dict(id=22), status="active", networks=dict(v4=[dict(type="public", ip_address="1.1.1.1")]))))
        self.enterContext(patch.object(do, "cli", side_effect=self.lookup))
        self.remote = self.enterContext(patch.dict(control, remote=self.ssh))
        self.enterContext(patch.dict(control, fingerprint=lambda *a: "pinned"))
        self.key = base64.b64encode(bytes(range(32))).decode()
        self.manager = self.state / "wg.pub"
        self.manager.write_text(self.key)
        self.identity = self.state / "operator"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", self.identity], check=True)
        self.deployments = []
        self.issue = False
        self.action("request", region="ams3")

    def action(self, action, **kwargs):
        args = SimpleNamespace(action=action, customer="demo", **kwargs)
        cli["run"](args, self.state)

    def provider_action(self, action, **kwargs):
        if action == "create":
            kwargs["created"]("44")
        if action == "roam":
            self.rules = {cli["WG"], cli["PUBLIC"]}
        if action == "open-peer":
            self.rules.add(cli["PEER"])

    def lookup(self, resource, *args):
        if resource == "ssh-key":
            return dict(public_key=self.identity.with_suffix(".pub").read_text())
        if resource == "droplet":
            return [dict(id=44)]
        if resource == "firewall":
            return [self.fw]
        self.fail(resource)

    def ssh(self, r, command, data=b"", timeout=45):
        if "systemd-creds" in command:
            return self.key
        if "nixos-rebuild test" in command:
            self.deployments.append(data)
            return "/var/tmp/everyware.abcdefgh"
        if command == cli["HEALTH"]:
            if self.issue:
                raise subprocess.CalledProcessError(1, "health")
            return self.key + "\neveryware_connections 2"
        if "invite" in command:
            return "ew1:1.1.1.1:ew-demo:pinned:temporary"
        return ""

    def provision(self):
        self.action("provision", confirm="create-ew-demo")

    def activate(self):
        self.action("activate", confirm="activate-44", manager=self.manager,
                    fingerprint="test", identity=self.identity)

    def phase(self):
        return json.loads(self.record.read_text())["phase"]

    def test_request_is_offline_and_cannot_be_replaced(self):
        for customer in ("demo", "../demo", "BAD"):
            with self.assertRaises(SystemExit):
                cli["run"](SimpleNamespace(action="request", customer=customer, region="ams3"), self.state)
        with self.assertRaises(SystemExit):
            self.action("provision", confirm="create-ew-someone")
        self.provider.assert_not_called()
        self.assertEqual(self.phase(), "requested")
        self.assertEqual(self.record.stat().st_mode & 0o777, 0o600)

    def test_ambiguous_create_is_not_repeated(self):
        self.provider.side_effect = [None, None, TimeoutError()]
        with self.assertRaises(TimeoutError):
            self.provision()
        self.assertEqual(self.phase(), "creating")
        with self.assertRaises(SystemExit):
            self.provision()
        self.assertEqual(self.provider.call_count, 3)

    def test_recover_after_id_recorded(self):
        def uncertain(action, **kwargs):
            if action == "create":
                kwargs["created"]("44")
                raise TimeoutError()
        self.provider.side_effect = uncertain
        with self.assertRaises(TimeoutError):
            self.provision()
        self.assertEqual(self.phase(), "created")
        self.provision()
        self.assertEqual(self.phase(), "awaiting-pin")
        self.assertEqual(self.provider.call_count, 3)

    def test_reject_changed_firewall_and_context(self):
        self.provision()
        with patch.dict(os.environ, DO_CONTEXT="other"), self.assertRaises(SystemExit):
            self.activate()
        self.fw["id"] = "different"
        with self.assertRaises(SystemExit):
            self.activate()
        self.assertFalse(self.deployments)

    def test_console_pin(self):
        key = base64.b64encode(b"test").decode()
        pin = base64.b64encode(hashlib.sha256(b"test").digest()).decode().rstrip("=")
        with patch("subprocess.check_output", return_value=f"1.1.1.1 ssh-ed25519 {key}"):
            self.assertEqual(cli["fingerprint"]("1.1.1.1", "SHA256:" + pin), key)
            with self.assertRaisesRegex(SystemExit, "mismatch"):
                cli["fingerprint"]("1.1.1.1", "SHA256:" + "X" * 43)

    def test_operator_key_mismatch_blocks_deployment(self):
        self.provision()
        with patch("subprocess.check_output", return_value="256 SHA256:wrong"):
            with self.assertRaisesRegex(SystemExit, "operator key"):
                self.activate()
        self.assertEqual(self.phase(), "awaiting-pin")
        self.assertFalse(self.deployments)

    def test_pending_firewall_does_not_trigger_creation(self):
        self.fw["status"] = "waiting"
        with self.assertRaisesRegex(SystemExit, "settled"):
            self.provision()
        self.assertEqual(self.phase(), "prepared")
        self.fw["status"] = "succeeded"
        self.provision()
        self.assertEqual([c.args[0] for c in self.provider.call_args_list], ["preflight", "prepare", "create"])

    def test_lifecycle(self):
        self.provision()
        self.issue = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.activate()
        self.assertEqual(self.phase(), "configured")
        with self.assertRaises(SystemExit):
            self.action("invite")
        self.issue = False
        self.activate()
        self.assertEqual(len(self.deployments), 1)
        with tarfile.open(fileobj=io.BytesIO(self.deployments[0])) as archive:
            config = archive.extractfile("hosts/local/default.nix").read().decode()
            self.assertIn("demo", config)
            self.assertIn("1.1.1.1", config)
            self.assertNotIn(str(self.state), config)
        self.assertEqual(self.phase(), "ready")
        self.action("health")
        with patch.object(sys.stdout, "isatty", return_value=False), self.assertRaises(SystemExit):
            self.action("invite")
        with patch.object(sys.stdout, "isatty", return_value=True):
            self.action("invite")
        self.assertEqual(self.phase(), "invited")
        self.assertNotIn("temporary", self.record.read_text())
        self.action("revoke", confirm="revoke-44")
        self.assertEqual(self.phase(), "revoked")
