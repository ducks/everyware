"""Cold archive format. Run as the state owner, never as root on a live host."""
import os
import sys
import tarfile
import tempfile
from pathlib import Path


def pack(root, output):
    def regular(member):
        if not (member.isdir() or member.isreg()):
            raise ValueError("refusing link or special file")
        return member

    if not (root / "data/secrets/transport_keypair").is_file():
        raise ValueError("missing identity")
    with tarfile.open(fileobj=output, mode="w|") as tar:
        for name in ("config", "data"):
            tar.add(root / name, arcname=name, filter=regular)


def unpack(root, source):
    if any(root.iterdir()):
        raise ValueError("restore needs empty state")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        with tarfile.open(fileobj=source, mode="r|") as tar:
            for member in tar:
                path = Path(member.name)
                if (path.is_absolute() or ".." in path.parts or
                        path.parts[:1] not in (("config",), ("data",)) or
                        not (member.isdir() or member.isreg())):
                    raise ValueError("unsafe archive entry")
                tar.extract(member, stage, filter="data")
        if not (stage / "config/config.toml").is_file() or not (
                stage / "data/secrets/transport_keypair").is_file():
            raise ValueError("incomplete archive")
        for name in ("data", "config"):
            (stage / name).rename(root / name)


if __name__ == "__main__":
    os.umask(0o077)
    state = Path("/var/lib/everyware")
    if sys.argv[1:] == ["pack"]:
        pack(state, sys.stdout.buffer)
    elif sys.argv[1:] == ["unpack"]:
        unpack(state, sys.stdin.buffer)
        # Consume trailing tar padding before the SSH sender exits.
        while sys.stdin.buffer.read(65536):
            pass
    else:
        raise SystemExit("expected pack or unpack")
