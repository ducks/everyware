"""Create a dedicated Droplet from the Everyware NixOS bootstrap image."""
import os
from pathlib import Path
import re
import shutil
import subprocess
from types import SimpleNamespace

import digitalocean as do
from provision_core import Plan, key_fingerprint, require

import control_plane as control


def configure(parser):
    parser.add_argument("--region", required=True, help="DigitalOcean region slug")
    parser.add_argument("--name", default="everyware-node", help="unique Droplet name and tag")
    parser.add_argument("--manager", type=Path, help="WireGuard .pub file (default: generate a dedicated pair)")


def plan(args):
    require(re.fullmatch("[a-z]+[0-9]+", args.region), "Invalid region")
    require(re.fullmatch("[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?", args.name), "Invalid Droplet name")
    target = dict(name=args.name, region=args.region,
                  manager=str(args.manager.expanduser().resolve()) if args.manager else None)
    return Plan(f"DigitalOcean: {args.name} in {args.region}, 2 vCPU, 4 GiB. "
                "Creates a billable Droplet up to $24/month before extras. "
                "Requires doctl, DO_CONTEXT, DO_ADMIN_IP, DO_IMAGE_ID and DO_KEY_ID. "
                "SSH stays restricted to your operator IPv4. Opens UDP 51820 and 31337.", target)


def environment(job):
    r = job.record
    require(shutil.which("doctl"), "Install doctl and authenticate a named context")
    os.environ.update(DO_NAME=r["target"]["name"], DO_REGION=r["target"]["region"],
                      DO_SIZE=control.SIZE, DO_ID=r.get("id", ""), DO_ROAMING_SSH="0")
    context = do.value("CONTEXT")
    if "context" in r:
        require(context == r["context"], "Resume with the original DO_CONTEXT")
        os.environ.update(DO_ADMIN_IP=r["admin"].split("/")[0], DO_IMAGE_ID=r["image"], DO_KEY_ID=r["key"])


def manager_key(job):
    supplied = job.record["target"]["manager"]
    if supplied:
        public = Path(supplied)
        require(public.suffix == ".pub", "Supply only a WireGuard .pub file")
    else:
        require(shutil.which("wg"), "Install WireGuard tools or supply --manager FILE.pub")
        private = job.path.parent / "management.key"
        public = private.with_suffix(".pub")
        if not private.exists():
            data = subprocess.check_output(["wg", "genkey"])
            with private.open("xb") as output:
                output.write(data)
        derived = subprocess.check_output(["wg", "pubkey"], input=private.read_bytes())
        if not public.exists():
            with public.open("xb") as output:
                output.write(derived)
        require(public.read_bytes() == derived, "Management key pair mismatch")
    require(re.fullmatch(r"[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=", public.read_text().strip()),
            "Expected a WireGuard public key")
    return public


def preflight(job):
    environment(job)
    r = job.record
    do.source()
    do.value("IMAGE_ID", r"[1-9]\d*")
    manager_key(job)
    key = do.value("KEY_ID", r"[1-9]\d*")
    remote = do.one(do.cli("ssh-key", "get", key))["public_key"].split()
    local = subprocess.check_output(["ssh-keygen", "-E", "sha256", "-lf", r["identity"]],
                                    timeout=10, text=True).split()
    require(len(remote) >= 2 and remote[0] == "ssh-ed25519" and local[1] == key_fingerprint(remote[1]),
            "Operator SSH identity differs from DO_KEY_ID")
    r.update(context=do.value("CONTEXT"), admin=do.source(), image=do.value("IMAGE_ID"), key=key)


def acquire(job):
    target = job.record["target"]
    job.checkpoint("requested", name=target["name"], region=target["region"], self_host=True)
    return resume(job)


def resume(job):
    environment(job)
    r = job.record
    if r["phase"] == "acquiring":
        return acquire(job)
    require(r["phase"] in ("requested", "prepared", "created"),
            "Unconfirmed provider request. Inspect do-discover before retrying. No mutation replayed.")
    control.provision(job.path, r, SimpleNamespace(confirm="create-" + r["name"]))
    return r["ip"]


def install(job):
    environment(job)
    r = job.record
    args = SimpleNamespace(confirm="activate-" + r["id"], fingerprint=key_fingerprint(r["pin"]),
                           manager=manager_key(job), identity=Path(r["identity"]))
    control.activate(job.path, r, args)
