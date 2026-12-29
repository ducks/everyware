"""Default installer for a fresh x86-64 Debian or Ubuntu systemd host."""
import subprocess
import sys

from provision_core import public_ip, remote, require

# Same release and SHA-256 as the NixOS module in flake.nix.
URL = "https://github.com/freenet/freenet-core/releases/download/v1.0.0/freenet-x86_64-unknown-linux-musl.tar.gz"
DIGEST = "c4b7d1bda2b5fc06fc01bbea9a247c70bbf64b13c7ea44df81d557377077affc"

UNIT = """[Unit]
Description=Everyware Freenet peer
Wants=network-online.target
After=network-online.target

[Service]
DynamicUser=yes
StateDirectory=everyware
StateDirectoryMode=0700
RuntimeDirectory=everyware
WorkingDirectory=/var/lib/everyware
Environment=HOME=/var/lib/everyware
ExecStartPre=/usr/bin/mkdir -p config data
ExecStart=/usr/local/lib/everyware/freenet network --network-address ADDRESS --network-port 31337 --public-network-address ADDRESS --public-network-port 31337 --ws-api-address 127.0.0.1 --ws-api-port 7509 --config-dir /var/lib/everyware/config --data-dir /var/lib/everyware/data --log-dir /run/everyware --log-level error --disable-auto-update --enable-event-log=false --telemetry-enabled=false --otel-telemetry-enabled=false --total-bandwidth-limit 1000000 --max-hosting-disk 5368709120 --shutdown-drain-secs 30
Restart=on-failure
RestartSec=10
TimeoutStopSec=90
NoNewPrivileges=yes
PrivateDevices=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK
UMask=0077
LimitCORE=0
MemoryMax=2560M
TasksMax=256
CPUQuota=150%

[Install]
WantedBy=multi-user.target
"""

INSTALL = """set -euo pipefail
. /etc/os-release
[[ $ID == ubuntu || $ID == debian ]] && [[ $(uname -m) == x86_64 ]] || {
    echo 'Expected x86-64 Debian or Ubuntu' >&2; exit 1;
}
test -d /run/systemd/system
for tool in curl sha256sum tar systemctl ip ss; do command -v "$tool" >/dev/null; done
ip -4 address show | grep -F 'inet ADDRESS/' >/dev/null
for path in /var/lib/everyware /var/lib/private/everyware /usr/local/lib/everyware /etc/systemd/system/everyware.service; do
    if [[ -e $path || -L $path ]]; then echo "Existing path $path. Stopping." >&2; exit 1; fi
done
if systemctl cat everyware.service >/dev/null 2>&1 || getent passwd everyware >/dev/null; then
    echo 'Existing service or account. Stopping.' >&2; exit 1
fi
test -z "$(ss -H -ltn sport = :7509)"
test -z "$(ss -H -lun sport = :31337)"
stage=$(mktemp -d)
cd "$stage"
trap 'rm -f -- "$stage/peer.tar.gz" "$stage/freenet" "$stage/peer.service"; rmdir "$stage"' EXIT
curl -fsSL --proto '=https' --proto-redir '=https' --max-time 180 URL -o peer.tar.gz
echo 'DIGEST  peer.tar.gz' | sha256sum -c - >&2
tar -xOzf peer.tar.gz freenet > freenet
cat > peer.service <<'EOF'
UNIT
EOF
mkdir -p /usr/local/lib
mkdir -m755 /usr/local/lib/everyware
install -m755 freenet /usr/local/lib/everyware/freenet
install -m644 peer.service /etc/systemd/system/everyware.service
systemctl daemon-reload
systemctl enable --now everyware.service
"""

# Freenet can serve HTTP while still resolving gateways. Sample the same
# systemd invocation for 30 seconds so a restart cannot satisfy the check.
HEALTH = """set -eu
probe() {
    systemctl is-active --quiet everyware.service &&
    curl --noproxy '*' --max-time 5 -fs http://127.0.0.1:7509/ >/dev/null
}
invocation() {
    systemctl show everyware.service --property=InvocationID --value
}
attempt=0
while :; do
    id=$(invocation)
    if [ -n "$id" ] && probe; then break; fi
    attempt=$((attempt + 1))
    [ "$attempt" -lt 12 ] || exit 1
    sleep 3
done
for sample in 1 2 3 4 5 6; do
    sleep 5
    probe || exit 1
    [ "$(invocation)" = "$id" ] || exit 1
done
"""


def install(job):
    record = job.record
    if record["phase"] == "awaiting-pin":
        script = INSTALL.replace("UNIT", UNIT).replace("ADDRESS", public_ip(record["ip"]))
        script = script.replace("URL", URL).replace("DIGEST", DIGEST)
        remote(record, "sudo -n /bin/bash -s", script.encode(), timeout=240)
        job.checkpoint("configured")
    require(record["phase"] == "configured", "Unexpected systemd installation state")
    print("Checking service and dashboard stability for 30 seconds after startup…",
          file=sys.stderr, flush=True)
    try:
        remote(record, HEALTH, timeout=180)
    except subprocess.CalledProcessError as error:
        if error.returncode == 255:
            raise
        raise SystemExit(
            "Peer did not stay healthy. Check sudo journalctl -u everyware.service "
            "on the server, then repeat the same provision command to retry."
        ) from error
