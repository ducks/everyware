"""Provider-independent checkpoints, SSH pinning and remote execution."""
import base64
from dataclasses import dataclass
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def public_ip(value):
    address = ipaddress.IPv4Address(value)
    require(address.is_global and not address.is_multicast, "Expected a public IPv4 address")
    return str(address)


@dataclass(frozen=True)
class Plan:
    description: str
    target: dict  # Non-secret, immutable resource selectors
    user: str = "operator"


@dataclass
class Job:
    args: object
    path: Path
    record: dict

    def checkpoint(self, phase, **values):
        save(self.path, self.record, phase, **values)


def save(path, record, phase, **values):
    record.update(values, phase=phase)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        json.dump(record, tmp, indent=2)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def key_fingerprint(key):
    digest = hashlib.sha256(base64.b64decode(key, validate=True)).digest()
    return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")


def fingerprint(address, expected):
    require(re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", expected), "Expected a console SHA256 fingerprint")
    raw = subprocess.check_output(["ssh-keyscan", "-T", "8", "-t", "ed25519", address],
                                  stderr=subprocess.DEVNULL, timeout=12, text=True)
    # Some OpenSSH versions print banner comments on stdout.
    keys = [line.split() for line in raw.splitlines() if line.strip() and not line.startswith("#")]
    require(len(keys) == 1, "Expected one Ed25519 key")
    fields = keys[0]
    require(len(fields) == 3 and fields[:2] == [address, "ssh-ed25519"], "Expected one Ed25519 key")
    require(key_fingerprint(fields[2]) == expected, "Console fingerprint mismatch")
    return fields[2]


def remote(r, command, data=b"", timeout=45):
    with tempfile.NamedTemporaryFile("w") as pins:
        pins.write(f"{r['ip']} ssh-ed25519 {r['pin']}\n")
        pins.flush()
        return subprocess.check_output([
            "ssh", "-F", "/dev/null", "-T", "-a", "-x", "-i", r["identity"],
            "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
            "-o", "StrictHostKeyChecking=yes", "-o", "GlobalKnownHostsFile=/dev/null",
            "-o", "HostKeyAlgorithms=ssh-ed25519", "-o", "UpdateHostKeys=no",
            "-o", f'UserKnownHostsFile="{pins.name}"', r.get("user", "operator") + "@" + r["ip"], command
        ], input=data, timeout=timeout).decode().strip()
