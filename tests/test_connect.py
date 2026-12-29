import os
from pathlib import Path
import subprocess
import tempfile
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

    def invoke(self, *options):
        return subprocess.run([CLI, "connect", *options], text=True, capture_output=True,
                              env={"HOME": str(self.home), "PATH": f"{self.home}:{os.environ['PATH']}"},
                              timeout=5)

    def test_invalid_inputs_do_not_launch_ssh(self):
        for value in ["0", "22", "65536", "-L", "0.0.0.0:7509"]:
            self.assertEqual(self.invoke("--port", value).returncode, 2)
        self.assertIn("no SSH identity", self.invoke().stderr)
        self.assertFalse((self.home / "args").exists())

    def test_fail_closed_and_local_only(self):
        result = self.invoke("--identity", self.identity)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Connected", result.stdout)
        args = (self.home / "args").read_text().splitlines()
        self.assertEqual(args[-1], "operator@192.0.2.10")
        self.assertEqual(args.count("-L"), 1)
        self.assertIn("127.0.0.1:7509:127.0.0.1:7509", args)
        self.assertNotIn("9100", " ".join(args))
        for expected in ("StrictHostKeyChecking=yes", "BatchMode=yes",
                         "ExitOnForwardFailure=yes", "-N", "-a", str(self.identity)):
            self.assertIn(expected, args)

    def test_wireguard_pins_same_host(self):
        self.invoke("--wireguard", "--port", "17509", "--identity", self.identity)
        args = (self.home / "args").read_text().splitlines()
        self.assertIn("HostKeyAlias=192.0.2.10", args)
        self.assertIn("127.0.0.1:17509:127.0.0.1:7509", args)
        self.assertEqual(args[-3:], ["-p", "17722", "operator@127.0.0.1"])

    def test_ready_then_ctrl_c_reaps_ssh(self):
        import runpy
        from types import SimpleNamespace
        from unittest.mock import patch

        cli = runpy.run_path(str(CLI))
        args = SimpleNamespace(port=7509, identity=self.identity, wireguard=False, customer=None)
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
