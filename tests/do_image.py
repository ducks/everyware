"""Boot the deliverable with synthetic ConfigDrive data in an empty network namespace."""
import fcntl
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess as sp
import sys
import tempfile
import time

if [line.split(":")[0].strip() for line in Path("/proc/net/dev").read_text().splitlines()[2:]] != ["lo"]:
    raise SystemExit("expected an isolated network namespace")
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    fcntl.ioctl(sock, 0x8914, struct.pack("16sH22x", b"lo", 1))

image = Path(sys.argv[1]).resolve(strict=True)
mac = "52:54:00:12:34:56"


def boot(tmp, key, number):
    disk = tmp / "overlay.qcow2"
    if not disk.exists():
        sp.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2",
                "-b", image, disk, "8G"], check=True)
    iso = tmp / "config.iso"
    if not iso.exists():
        meta = tmp / "seed/openstack/latest"
        meta.mkdir(parents=True)
        keys = {"operator": key.with_suffix(".pub").read_text().strip()} if number else {}
        (meta / "meta_data.json").write_text(json.dumps({
            "uuid": f"00000000-0000-4000-8000-{number:012d}",
            "hostname": "test", "public_keys": keys,
        }))
        (meta / "network_data.json").write_text(json.dumps({
            "links": [{"id": "eth0", "type": "phy", "ethernet_mac_address": mac}],
            "networks": [{"id": "public", "type": "ipv4", "link": "eth0",
                          "ip_address": "10.0.2.15", "netmask": "255.255.255.0",
                          "routes": [{"network": "0.0.0.0", "netmask": "0.0.0.0", "gateway": "10.0.2.2"}]}],
            "services": [{"type": "dns", "address": "10.0.2.3"}],
        }))
        (meta / "user_data").write_text("#!/bin/sh\ntouch /tmp/should-not-execute\n")
        sp.run(["xorriso", "-as", "mkisofs", "-quiet", "-V", "config-2", "-J", "-R",
                "-o", iso, tmp / "seed"], check=True)
    serial = tmp / "serial"
    serial.write_text("")
    vm = sp.Popen(["qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-m", "2048",
                   "-smp", "2", "-display", "none", "-monitor", "none", "-no-reboot",
                   "-serial", f"file:{serial}", "-drive", f"file={disk},if=virtio,format=qcow2",
                   "-cdrom", iso, "-boot", "c", "-device", f"virtio-net-pci,netdev=net,mac={mac}",
                   "-netdev", "user,id=net,restrict=on,hostfwd=tcp:127.0.0.1:2222-:22"])
    known = tmp / "hosts"
    ssh = ["ssh", "-F", "/dev/null", "-o", "BatchMode=yes", "-o", "ConnectTimeout=2",
           "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "StrictHostKeyChecking=accept-new",
           "-o", f"UserKnownHostsFile={known}", "-o", "HostKeyAlgorithms=ssh-ed25519",
           "-i", key, "-p", "2222"]
    operator = "operator@127.0.0.1"
    try:
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            if vm.poll() is not None:
                raise RuntimeError("guest stopped early")
            log = re.sub(r"\x1b\[[0-9;]*m", "", serial.read_text(errors="replace"))
            if not number and "everyware-bootstrap" in log and "Dependency failed for SSH Daemon" in log:
                assert "Started SSH Daemon" not in log
                return
            if number and "everyware-bootstrap.service: Failed" in log:
                raise RuntimeError("key bootstrap failed")
            if "SHA256:" in log:
                result = sp.run(ssh + [operator, "sudo -n id -u"], capture_output=True, timeout=10)
                if result.stdout.strip() == b"0":
                    break
            time.sleep(1)
        else:
            raise RuntimeError("guest SSH unavailable")
        assert number, "authorized access without metadata"
        fingerprint = sp.check_output(["ssh-keygen", "-lf", known], text=True).split()[1]
        assert fingerprint in log
        assert sp.run(ssh + ["root@127.0.0.1", "true"], capture_output=True, timeout=10).returncode
        if number == 2:
            wrong = ssh.copy()
            wrong[wrong.index(key)] = tmp.parent / "1/id"
            denied = sp.run(wrong + [operator, "true"], capture_output=True, timeout=10)
            assert denied.returncode and b"Permission denied" in denied.stderr
        check = """
          set -eu
          for unit in cloud-init.service sshd.service firewall.service; do
            systemctl is-active --quiet "$unit"
          done
          ip -4 address | grep -q "10.0.2.15/24"
          ip -4 route | grep -q "default via 10.0.2.2"
          test ! -e /tmp/should-not-execute
          test ! -e /var/lib/everyware
          test ! -e /home/operator/.ssh/authorized_keys
          test "$(systemctl show everyware.service -p LoadState --value)" = not-found
          test "$(systemctl show do-agent.service -p LoadState --value)" = not-found
          test "$(df -B1 --output=size / | tail -1)" -gt 6442450944
          sudo -n sshd -T -f /etc/ssh/sshd_config | grep -ix 'passwordauthentication no'
          sudo -n sshd -T -f /etc/ssh/sshd_config | grep -ix 'permitrootlogin no'
          if ss -lntu | grep -Eq ':(7509|9100|31337) '; then exit 1; fi
          cat /etc/machine-id
        """
        output = sp.check_output(ssh + [operator, check], text=True, timeout=30)
        if number == 1 and not (tmp / "verified").exists():
            sp.run(ssh + [operator, "sudo -n nix-store --verify --check-contents"],
                   timeout=300, check=True)
            (tmp / "verified").touch()
            print("guest store verification passed", flush=True)
        machine = output.strip().splitlines()[-1]
        assert re.fullmatch("[0-9a-f]{32}", machine)
        sp.run(ssh + [operator, "sudo -n systemctl poweroff --no-block"], timeout=10, check=True)
        vm.wait(timeout=45)
        return fingerprint, machine
    except Exception:
        lines = serial.read_text(errors="replace").splitlines()
        print("\n".join(x for x in lines if re.search("ailed|rror|cloud-init|bootstrap", x))[-3000:], file=sys.stderr)
        print("\n".join(lines[-14:]), file=sys.stderr)
        raise
    finally:
        if vm.poll() is None:
            vm.kill()
            vm.wait()


with tempfile.TemporaryDirectory(prefix=".do-test-", dir=".") as work:
    root = Path(work).resolve()
    for n in [1, 2]:
        instance = root / str(n)
        instance.mkdir()
        key = instance / "id"
        sp.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
        identity = boot(instance, key, n)
        if n == 1:
            first = identity
            assert boot(instance, key, n) == first
            print("first boot and restart passed", flush=True)
        else:
            assert all(a != b for a, b in zip(first, identity))
            print("fresh host keys and machine identity passed")
    empty = root / "no-key"
    empty.mkdir()
    boot(empty, key, 0)
    print("missing metadata key blocked SSH")
