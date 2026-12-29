"""Assemble a reproducible executable Python archive from public inputs only."""
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = ("scripts/provision.py", "scripts/provision_core.py", "scripts/systemd_peer.py",
         "scripts/control_plane.py", "scripts/digitalocean.py", "scripts/host", "scripts/archive.py",
         "scripts/metrics.py", "flake.nix", "flake.lock", "modules/access.nix",
         "modules/peer.nix", "hosts/example/hardware.nix", "LICENSE")


def build(path):
    files = {name: ROOT / name for name in FILES}
    files["__main__.py"] = ROOT / "scripts/everyware"
    for provider in sorted((ROOT / "scripts/providers").glob("*.py")):
        files[provider.relative_to(ROOT).as_posix()] = provider
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as output:
        output.write(b"#!/usr/bin/env python3\n")
        with ZipFile(output, "w") as archive:
            for name, source in files.items():
                if source.is_symlink() or not source.is_file():
                    raise ValueError(f"Expected a regular file for {name}")
                archive.writestr(ZipInfo(name), source.read_bytes(), compress_type=ZIP_DEFLATED)
    path.chmod(0o755)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
