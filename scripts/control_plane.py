"""Manage dedicated Everyware peers from a private operator workstation."""
import argparse
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import digitalocean as do
from digitalocean import require
from provision_core import save, remote, key_fingerprint, fingerprint

ROOT = Path(__file__).resolve().parents[1]
SIZE = "s-2vcpu-4gb"
WG = ("udp", "51820", "0.0.0.0/0")
PUBLIC = ("tcp", "22", "0.0.0.0/0")
PEER = ("udp", "31337", "0.0.0.0/0")


def check_target(record):
    did, name = record["id"], record["name"]
    host = do.existing(did, name, record["region"])
    require(host["status"] == "active" and str(host["image"]["id"]) == record["image"],
            "Wait for the expected image and active Droplet")
    address = do.one([n for n in host["networks"]["v4"] if n["type"] == "public"])["ip_address"]
    ip = ipaddress.IPv4Address(address)
    require(ip.is_global and not ip.is_multicast and record.get("ip", address) == address,
            "Unexpected public address")
    fw = do.firewall(name)
    attached = do.one(do.cli("firewall", "list-by-droplet", did))
    require(fw["id"] == attached["id"] == record["firewall"] and
            str(do.one(do.cli("droplet", "list", "--tag-name", name))["id"]) == did,
            "Expected an exclusive tag and the original dedicated firewall")
    return address, do.rules(fw)


def change(record, action, **options):
    os.environ["DO_CONFIRM"] = action + "-" + (
        record["name"] if action in ("prepare", "create") else record["id"])
    do.main(action, **options)


def wait_for_firewall(r, expected):
    # Read only while DigitalOcean applies a change. Never replay the mutation.
    for attempt in range(16):
        entries = [f for f in do.cli("firewall", "list")
                   if f["name"] == r["name"] or r["name"] in (f.get("tags") or [])]
        if entries:
            fw = do.one(entries)
            require(fw["name"] == r["name"] and fw.get("tags") == [r["name"]] and
                    fw["id"] == r.get("firewall", fw["id"]) and not fw.get("droplet_ids"),
                    "Unexpected firewall identity")
            if (fw["status"] == "succeeded" and not fw.get("pending_changes")
                    and do.rules(fw) == expected):
                return fw
        if attempt < 15:
            time.sleep(2)
    raise SystemExit("Firewall has not settled. Inspect provider status before retrying.")


def provision(path, r, args):
    require(args.confirm == "create-" + r["name"], "Confirm the specific billable Droplet")
    managed = set()
    for sibling in path.parent.glob("*.json"):
        peer = json.loads(sibling.read_text())
        if peer.get("context") == do.value("CONTEXT") and sibling != path and "id" in peer:
            managed.add((peer["id"], peer["name"]))
    if r["phase"] == "requested":
        context = do.value("CONTEXT")
        admin = do.source()
        image = do.value("IMAGE_ID", r"[1-9]\d*")
        key = do.value("KEY_ID", r"[1-9]\d*")
        do.main("preflight", managed=managed)
        save(path, r, "preparing", context=context, admin=admin, image=image, key=key)
        change(r, "prepare", managed=managed)
        save(path, r, "prepared")
    if r["phase"] == "prepared":
        fw = wait_for_firewall(r, {WG, ("tcp", "22", r["admin"])})
        save(path, r, "creating", firewall=fw["id"])
        change(r, "create", managed=managed, created=lambda did: save(path, r, "created", id=did))
    require(r["phase"] == "created", "Inspect status and provider resources before continuing")
    address, rules = check_target(r)
    require(rules == {WG, ("tcp", "22", r["admin"])}, "Unexpected bootstrap firewall")
    save(path, r, "awaiting-pin", ip=address)
    print(f"Verify the ED25519 fingerprint from the provider console for {address}.")


def bundle(r):
    # Generate a fresh mini-flake without reading the operator's hosts/local.
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for name in ("scripts/host", "scripts/archive.py", "scripts/metrics.py",
                     "flake.nix", "flake.lock", "modules/access.nix", "modules/peer.nix"):
            dest = stage / name
            dest.parent.mkdir(exist_ok=True)
            shutil.copy(ROOT / name, dest)
        local = stage / "hosts/local"
        local.mkdir(parents=True)
        shutil.copy(ROOT / "hosts/example/hardware.nix", local)
        settings = dict(interface="ens3", publicIPv4=r["ip"], adminKey=r["admin_key"],
                        serverKey=r["server_key"], managerKey=r["manager"], customerId=None if r.get("self_host") else r["customer"],
                        enablePeer=True, publicSSH=True)
        (local / "default.nix").write_text(
            '{ ... }: { imports = [ ./hardware.nix ]; system.stateVersion = "26.11";\n'
            'networking.hostName = "' + r["name"] + '";\n'
            'nix.settings.experimental-features = [ "nix-command" "flakes" ];\n'
            "everyware = builtins.fromJSON " + json.dumps(json.dumps(settings)) + "; }\n")
        return subprocess.check_output([stage / "scripts/host", "bundle"])


BOOTSTRAP = """sudo -n bash -euo pipefail -c '
test "$(findmnt -n -o LABEL /)" = nixos
ip -4 addr show dev ens3 | grep -Fq "inet ADDRESS/"
install -d -m700 /etc/credstore.encrypted
key=/etc/credstore.encrypted/wg.key
if ! test -f "$key"; then
    test ! -e /var/lib/everyware
    wg genkey | systemd-creds encrypt --with-key=host --name=wg.key - "$key"
fi
systemd-creds decrypt "$key" - | wg pubkey
'"""

DEPLOY = """sudo -n bash -euo pipefail -c '
stage=$(mktemp -d /var/tmp/everyware.XXXXXXXX)
tar -xf - -C "$stage"
nixos-rebuild test --flake "path:$stage#peer" >&2
echo "$stage"
'"""

SERVICES = ("sudo -n systemctl is-active --quiet wireguard-wg0.service && "
            "sudo -n systemctl is-active --quiet everyware.service")
HEALTH = SERVICES + """ &&
sudo -n wg show wg0 public-key &&
curl --max-time 8 -fsS http://127.0.0.1:7509/ >/dev/null &&
curl --max-time 15 -fsS http://127.0.0.1:9100/metrics | grep -E "^everyware_connections [1-9][0-9]*$"
"""


def healthy(r):
    result = remote(r, HEALTH).splitlines()
    require(len(result) == 2 and result[0] == r["server_key"], "Check WireGuard and peer connectivity")


def activate(path, r, args):
    require(args.confirm == "activate-" + r["id"], "Confirm public SSH and Freenet for this Droplet ID")
    address, rules = check_target(r)
    restricted = {WG, ("tcp", "22", r["admin"])}
    self_host = r.get("self_host", False)
    public = restricted if self_host else {WG, PUBLIC}
    require(rules in (restricted, public, public | {PEER}), "Unexpected firewall")
    if r["phase"] == "awaiting-pin":
        require(rules == restricted and args.fingerprint and args.manager and args.identity,
                "Supply --fingerprint, --manager and --identity while SSH is restricted")
        identity = args.identity.resolve(strict=True)
        require(args.manager.suffix == ".pub", "Use a public WireGuard .pub file")
        manager = args.manager.read_text().strip()
        require(re.fullmatch(r"[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=", manager),
                "Expected a WireGuard public key file")
        admin = do.one(do.cli("ssh-key", "get", r["key"]))["public_key"].split()[:2]
        require(len(admin) == 2 and admin[0] == "ssh-ed25519" and re.fullmatch(r"[A-Za-z0-9+/]{68}", admin[1]),
                "Expected an Ed25519 operator key")
        local = subprocess.check_output(["ssh-keygen", "-E", "sha256", "-lf", identity],
                                        text=True, timeout=10).split()
        require(len(local) >= 2 and local[1] == key_fingerprint(admin[1]),
                "Local operator key differs from the provider key")
        pin = fingerprint(address, args.fingerprint)
        for other in path.parent.glob("*.json"):
            if other != path:
                sibling = json.loads(other.read_text())
                require(sibling.get("pin") != pin and sibling.get("manager") != manager,
                        "Never reuse a host key or WireGuard management key across peers")
        save(path, r, "pinned", pin=pin, manager=manager, admin_key=" ".join(admin), identity=str(identity))
    if r["phase"] == "pinned":
        require(rules == restricted, "Bootstrap SSH must still be restricted")
        key = remote(r, BOOTSTRAP.replace("ADDRESS", address))
        require(re.fullmatch(r"[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=", key), "Expected server public key")
        save(path, r, "bootstrapped", server_key=key)
    if r["phase"] == "bootstrapped":
        require(rules == restricted, "Deployment requires restricted SSH")
        stage = remote(r, DEPLOY, bundle(r), timeout=1800)
        require(re.fullmatch("/var/tmp/everyware[.][A-Za-z0-9]{8}", stage), "Invalid deployment path")
        save(path, r, "tested", stage=stage)
    if r["phase"] == "tested":
        require(rules == restricted, "Activation requires restricted SSH")
        remote(r, SERVICES)
        remote(r, 'sudo -n nixos-rebuild switch --flake path:' + r["stage"] + '#peer', timeout=1800)
        save(path, r, "configured")
    require(r["phase"] == "configured", "Expected a provisioned peer")
    remote(r, SERVICES)
    if not self_host and rules == restricted:
        change(r, "roam")
        wait_for_firewall(r, {WG, PUBLIC})
        _, rules = check_target(r)
    if rules == public:
        remote(r, "sudo -n id -u")
        change(r, "open-peer", restricted_ssh=self_host)
        wait_for_firewall(r, public | {PEER})
        _, rules = check_target(r)
    require(rules == public | {PEER}, "Wait for firewall changes and retry activation")
    for attempt in range(7):
        try:
            healthy(r)
            break
        except subprocess.CalledProcessError as exc:
            if exc.returncode == 255 or attempt == 6:
                raise
            time.sleep(5)
    save(path, r, "ready")


def run(args, directory):
    if args.action == "status":
        for path in sorted(directory.glob("*.json")):
            r = json.loads(path.read_text())
            print(r["customer"], r["region"], r["phase"], r.get("id", "-"))
        return
    customer = args.customer
    require(re.fullmatch("[a-z][a-z0-9-]{0,23}", customer) and not customer.endswith("-"),
            "Use an opaque lowercase customer ID of 1-24 characters")
    path = directory / (customer + ".json")
    if args.action == "request":
        require(re.fullmatch("[a-z]+[0-9]+", args.region), "Invalid region")
        require(not path.exists(), "Customer already registered")
        save(path, dict(customer=customer, name="ew-" + customer, region=args.region), "requested")
        print("Request saved. No resources created.")
        return
    require(path.is_file(), "Unknown customer")
    r = json.loads(path.read_text())
    require(r["customer"] == customer and r["name"] == "ew-" + customer, "Mismatched state")
    os.environ.update(DO_NAME=r["name"], DO_REGION=r["region"], DO_SIZE=SIZE,
                      DO_ID=r.get("id", ""), DO_ROAMING_SSH="1")
    if "context" in r:
        require(do.value("CONTEXT") == r["context"], "Use the original provider context")
        os.environ.update(DO_ADMIN_IP=r["admin"].split("/")[0], DO_IMAGE_ID=r["image"], DO_KEY_ID=r["key"])
    if args.action == "provision":
        provision(path, r, args)
    elif args.action == "activate":
        require("ip" in r, "Finish provisioning first")
        activate(path, r, args)
    else:
        require(r["phase"] in ("ready", "invited", "revoked"), "Finish activation first")
        _, rules = check_target(r)
        account = "ew-" + customer
        if args.action == "revoke":
            require(args.confirm == "revoke-" + r["id"], "Confirm revocation for this Droplet ID")
            remote(r, "sudo -n everyware-access revoke " + account)
            save(path, r, "revoked")
        else:
            require(rules == {WG, PUBLIC, PEER}, "Unexpected customer firewall")
            healthy(r)
            if args.action == "invite":
                require(sys.stdout.isatty(), "Issue invitations only in a private terminal")
                token = remote(r, "sudo -n everyware-access invite " + account)
                prefix = f"ew1:{r['ip']}:{account}:{r['pin']}:"
                require(token.startswith(prefix) and re.fullmatch("[A-Za-z0-9+/]+=*", token[len(prefix):]),
                        "Unexpected invitation")
                save(path, r, "invited")
                print(token)
                return
    print(customer, r["phase"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path.home() / ".local/state/everyware-control")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status", help="list local requests and checkpoints")
    for action, help_text in [
        ("request", "register a customer and region offline"),
        ("provision", "create a billable Droplet and dedicated firewall"),
        ("activate", "configure the peer, enable public SSH and Freenet, check health"),
        ("health", "verify provider, firewall, tunnel key, dashboard and neighbors"),
        ("invite", "issue a single-use invitation in a private terminal"),
        ("revoke", "disconnect the customer and invalidate access")]:
        cmd = sub.add_parser(action, help=help_text)
        cmd.add_argument("customer")
        if action == "request":
            cmd.add_argument("region")
        if action in ("provision", "activate", "revoke"):
            cmd.add_argument("--confirm", required=True)
        if action == "activate":
            cmd.add_argument("--fingerprint")
            cmd.add_argument("--manager", type=Path, help="WireGuard management public key file")
            cmd.add_argument("--identity", type=Path, help="operator SSH private key path")
    args = parser.parse_args()
    os.umask(0o077)
    args.state.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = args.state.stat()
    require(info.st_uid == os.getuid() and not info.st_mode & 0o077, "Use a private state directory (0700)")
    with (args.state / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(args, args.state)
