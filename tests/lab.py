"""Run only under unshare -Urn. Use the evaluated service command."""
import base64
import fcntl
import struct
import json
import os
import shutil
import signal
import socket
import subprocess as sp
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, "scripts")
from metrics import connections

if [line.split(":")[0].strip() for line in Path("/proc/net/dev").read_text().splitlines()[2:]] != ["lo"]:
    raise SystemExit("expected an empty network namespace")

with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    fcntl.ioctl(sock, 0x8914, struct.pack("16sH22x", b"lo", 1))
args = json.load(sys.stdin)["command"]
assert args.split()[0] == shutil.which("freenet")
os.umask(0o077)


@contextmanager
def node(home, gateway=None):
    home.mkdir(exist_ok=True)
    for d in ("config", "data", "log"):
        (home / d).mkdir(exist_ok=True)
    command = args.replace("/var/lib/everyware", str(home)).replace("/run/everyware", str(home / "log"))
    command = command.replace("198.51.100.42", "127.0.0.1")
    if gateway is None:
        command = command.replace("31337", "31338").replace("7509", "7510")
    flags = ["--gateway", gateway] if gateway else ["--is-gateway"]
    with (home / "output").open("w") as out:
        proc = sp.Popen(command.split() + ["--skip-load-from-network"] + flags,
                        env={"HOME": str(home)}, cwd=home, stdout=out, stderr=out)
        try:
            for _ in range(150):
                if proc.poll() is not None:
                    raise RuntimeError((home / "output").read_text()[-800:])
                if gateway is None:
                    if (home / "data/secrets/transport_keypair").exists():
                        break
                elif connections():
                    break
                time.sleep(.2)
            else:
                raise RuntimeError("no connection")
            yield proc
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
                try:
                    assert proc.wait(90) == 0
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    os.environ["HOME"] = tmp
    peer = root / "peer"
    secret = Path("data/secrets/transport_keypair")
    with node(root / "gateway"):
        public = sp.check_output(["wg", "pubkey"], input=base64.b64encode(
            bytes.fromhex((root / "gateway" / secret).read_text())))
        gateway = "127.0.0.1:31338," + base64.b64decode(public).hex()
        with node(peer, gateway) as proc:
            identity = (peer / secret).read_bytes()
            print("connected", connections(), flush=True)
            assert b'telemetry-enabled = false' in (peer / "config/config.toml").read_bytes()
            assert sp.check_output(["curl", "-fsS", "--noproxy", "*", "http://127.0.0.1:7509/"])
            from measure import measure
            measure(proc.pid, peer, False)
            measure(proc.pid, peer, True)
            proc.kill()
            proc.wait()
        with node(peer, gateway):
            assert (peer / secret).read_bytes() == identity
            print("reconnected after SIGKILL with same identity")
        from recovery import roundtrip
        restored = roundtrip(root, peer)
        shutil.rmtree(peer)
        restored.rename(peer)  # upstream config records absolute paths
        restored = peer
        with node(restored, gateway):
            assert (restored / secret).read_bytes() == identity
            print("encrypted restore reconnected with same identity")
