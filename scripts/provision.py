"""Interactive, resumable self-hosting with a provider chosen at runtime."""
import argparse
import fcntl
import importlib
import json
import os
from pathlib import Path
import pkgutil
import re
import shutil
import sys

import providers
from provision_core import Job, fingerprint, key_fingerprint, public_ip, require
from systemd_peer import install as install_systemd


def status(argv, config):
    parser = argparse.ArgumentParser(prog="everyware provision status",
                                     description="Read the last local checkpoint without connecting.")
    parser.add_argument("--json", action="store_true", help="print a machine-readable summary")
    args = parser.parse_args(argv)
    folder = config / "self-host"
    running = False
    try:
        with (folder / "lock").open("rb") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                running = True
    except FileNotFoundError:
        pass
    try:
        record = json.loads((folder / "state.json").read_text())
        if not isinstance(record, dict) or not all(
                isinstance(record.get(k), str) and re.fullmatch("[a-z0-9_-]+", record[k])
                for k in ("provider", "phase")):
            raise ValueError
    except FileNotFoundError:
        record = {}
    except ValueError:
        raise SystemExit("Invalid provisioning checkpoint. Inspect self-host/state.json before retrying.")

    phase = record.get("phase", "not-started")
    profile = (config / "config.json").is_file()
    if running:
        hint = "Provisioning is running. Wait for it to finish or check its terminal."
    elif phase == "not-started":
        hint = ("A connection profile already exists. Run everyware doctor." if profile else
                "Preview a target with everyware provision --help.")
    elif phase in ("creating", "preparing", "acquiring"):
        hint = "Acquisition may be incomplete. Inspect provider resources before retrying."
    elif phase == "awaiting-pin" and not record.get("pin"):
        hint = "Verify the ED25519 fingerprint in the server console, then resume with the same options."
    elif phase == "ready":
        hint = "Run everyware connect --check." if profile else "Run everyware setup."
    else:
        hint = "Check the server and provider, then resume everyware provision with the original options."
    # Only report explicitly selected fields. Provider records may contain sensitive paths and keys.
    result = dict(provider=record.get("provider"), phase=phase, running=running,
                  profile=profile, next=hint)
    if args.json:
        print(json.dumps(result))
    else:
        print("Everyware / Local provisioning status")
        print("Provider:", result["provider"] or "none")
        print("Last checkpoint:", phase)
        print("Connection profile:", "saved" if profile else "not configured")
        print(hint)
    return 0


def discover():
    return {item.name: "providers." + item.name
            for item in pkgutil.iter_modules(providers.__path__)
            if not item.name.startswith("_") and not item.ispkg}


def parse(argv, available):
    parser = argparse.ArgumentParser(prog="everyware provision", add_help=False, allow_abbrev=False,
                                     description="Provision a dedicated Freenet peer. Use --plan for an offline preview.",
                                     epilog="Check progress offline with everyware provision status [--json].")
    parser.add_argument("--provider", choices=sorted(available), default="existing",
                        help="select a provider, then add --help for its options")
    selected, _ = parser.parse_known_args(argv)
    parser.add_argument("-h", "--help", action="help")
    parser.add_argument("--identity", type=Path, default=Path.home() / ".ssh/id_ed25519",
                        help="operator SSH identity (default ~/.ssh/id_ed25519)")
    parser.add_argument("--fingerprint", help="ED25519 SHA256 fingerprint from the server console")
    parser.add_argument("--plan", "--dry-run", action="store_true", help="no network or state changes")
    parser.add_argument("--confirm", help="exact confirmation from the displayed plan")
    provider = importlib.import_module(available[selected.provider])
    if hasattr(provider, "configure"):
        provider.configure(parser.add_argument_group(selected.provider, provider.__doc__))
    return parser.parse_args(argv), provider


def prompt(message):
    require(sys.stdin.isatty(), "Run interactively or supply the requested option")
    return input(message).strip()


def execute(args, provider, plan, path):
    identity = str(args.identity.expanduser().resolve(strict=True))
    require(Path(identity).is_file(), "Expected an SSH identity file")
    for tool in ("ssh", "ssh-keyscan", "ssh-keygen"):
        require(shutil.which(tool), f"Install {tool} before provisioning")
    selectors = dict(provider=args.provider, target=plan.target, user=plan.user, identity=identity)
    record = json.loads(path.read_text()) if path.exists() else dict(selectors, phase="new")
    require(all(record.get(k) == v for k, v in selectors.items()),
            "Saved target differs. Resume with the original options or use a separate XDG_CONFIG_HOME.")
    job = Job(args, path, record)
    if record["phase"] == "ready":
        return
    if "ip" not in record:
        if record["phase"] == "new":
            if hasattr(provider, "preflight"):
                provider.preflight(job)
            job.checkpoint("acquiring")
            address = provider.acquire(job)
        else:
            require(hasattr(provider, "resume"), "Inspect the interrupted acquisition before retrying")
            address = provider.resume(job)
        job.checkpoint("awaiting-pin", ip=public_ip(address))
    address = public_ip(record["ip"])
    if "pin" not in record:
        print(f"Check the ED25519 host key on {address} using the provider console.")
        print("Console command: ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub")
        expected = args.fingerprint or prompt("Paste the SHA256 fingerprint: ")
        job.checkpoint("awaiting-pin", pin=fingerprint(address, expected))
    if args.fingerprint:
        require(key_fingerprint(record["pin"]) == args.fingerprint, "Saved fingerprint differs")
    installer = getattr(provider, "install", install_systemd)
    installer(job)
    job.checkpoint("ready")


def main(argv, config):
    if argv[:1] == ["status"]:
        return status(argv[1:], config)
    args, provider = parse(argv, discover())
    plan = provider.plan(args)
    require(re.fullmatch("[a-z_][a-z0-9_-]{0,31}", plan.user), "Invalid SSH login")
    confirmation = "provision-" + plan.target["name"]
    print(plan.description)
    print("This enables a public Freenet peer. The dashboard stays on loopback.")
    print("Confirmation:", confirmation)
    if args.plan:
        return 0
    require(not any((config / name).exists() for name in ("config.json", "known_hosts", "identity")),
            "Existing profile or enrollment found. Use a separate XDG_CONFIG_HOME for this peer.")
    require((args.confirm or prompt("Type the confirmation to proceed: ")) == confirmation,
            "Provisioning cancelled")
    os.umask(0o077)
    folder = config / "self-host"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = folder.stat()
    require(info.st_uid == os.getuid() and not info.st_mode & 0o077, "Use private state permissions (0700)")
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        execute(args, provider, plan, folder / "state.json")
    print("Peer ready. Run everyware setup, then everyware connect --check.")
    return 0
