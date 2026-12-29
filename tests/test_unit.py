import io
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, "scripts")
import archive
import metrics


class Safety(unittest.TestCase):
    def test_reject_unsafe_entries(self):
        for path, kind in [("data/../x", tarfile.REGTYPE), ("/config", tarfile.REGTYPE),
                           ("data/link", tarfile.SYMTYPE), ("data/fifo", tarfile.FIFOTYPE)]:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as tar:
                entry = tarfile.TarInfo(path)
                entry.type = kind
                tar.addfile(entry)
            buf.seek(0)
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(ValueError, "unsafe"):
                    archive.unpack(Path(tmp), buf)
                self.assertEqual(list(Path(tmp).iterdir()), [])

    @patch("metrics.query")
    def test_aggregate_only(self, query):
        unit = "ActiveState=active\nCPUUsageNSec=123\nMemoryCurrent=100\nNRestarts=4"
        query.side_effect = [unit, "  Active connections: 3\nPeer ID: PRIVATE", unit, "PRIVATE"]
        output = metrics.sample("lo", "1.0.0")
        self.assertIn("everyware_connections 3\n", output)
        self.assertNotIn("PRIVATE", output)
        output = metrics.sample("lo", "1.0.0")
        self.assertIn("everyware_diagnostics_up 0", output)
        self.assertNotIn("everyware_connections", output)
