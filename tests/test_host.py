import io
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest


class HostBundle(unittest.TestCase):
    def test_explicit_deployment_inputs(self):
        files = {"flake.nix", "flake.lock", "modules/access.nix", "modules/peer.nix",
                 "scripts/archive.py", "scripts/metrics.py", "hosts/local/default.nix",
                 "hosts/local/hardware.nix"}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "scripts").mkdir()
            host = root / "scripts/host"
            shutil.copy(Path(__file__).resolve().parents[1] / "scripts/host", host)

            def bundle():
                return subprocess.run([host, "bundle"], capture_output=True)

            config = "hosts/local/default.nix"
            for name in (files - {config}) | {"hosts/local/private.key", ".env"}:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            missing = bundle()
            self.assertEqual(missing.returncode, 2)
            self.assertEqual(missing.stdout, b"")
            (root / config).touch()
            result = bundle()
            self.assertEqual(result.returncode, 0, result.stderr)
            with tarfile.open(fileobj=io.BytesIO(result.stdout)) as archive:
                self.assertCountEqual(archive.getnames(), files)
            (root / config).rename(root / "saved.nix")
            (root / config).symlink_to("private.key")
            self.assertEqual(bundle().returncode, 2)
