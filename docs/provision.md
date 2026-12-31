# Provision your own Freenet peer

Install [Everyware 20261229.1 or later](../README.md#install-connect) or
run `./scripts/everyware` from a checkout on your Linux workstation. Use Python 3.10+, OpenSSH and a dedicated
server with console access. Load a passphrase-protected Ed25519 identity
in your SSH agent before starting.

You can preview any plan with `--plan`. This makes no network calls and
writes no profile or provider state. Running without that flag prompts
for a target-specific confirmation and enables a public Freenet peer.
Check your host's terms, resource limits and network allowances first.

## Keep your current connection

Provisioning refuses to replace an existing profile. If you already have
one, use a separate configuration directory in a new terminal. Use that
same environment for provisioning, setup and future connections.

```sh
export XDG_CONFIG_HOME="$HOME/.config/everyware-second-peer"
```

## Option A · Bring an existing VPS

Use a fresh x86-64 Debian or Ubuntu server with systemd, a public IPv4
on its interface, an SSH account with passwordless sudo and local TCP
forwarding enabled. The server needs Bash, curl, GNU tar, gzip, coreutils,
getent and iproute2. Keep the dashboard private. Allow inbound UDP 31337
at your provider and host firewall. Keep TCP 22 limited to your own
management addresses. Everyware leaves SSH and the firewall unchanged.

Replace the shell variables with your server address and SSH login.

```sh
everyware provision --host "$VPS_IP" --user "$SSH_USER" --plan
everyware provision --host "$VPS_IP" --user "$SSH_USER"
```

The default provider is `existing`. The installer checks the platform,
address, service name, data directories and ports. It downloads the same
pinned Freenet archive as the NixOS module, verifies SHA-256 and installs
a private systemd service at `/etc/systemd/system/everyware.service`.
The binary lives under `/usr/local/lib/everyware` and state under
`/var/lib/everyware`. The dashboard binds to loopback. After the dashboard first
responds, Everyware checks it every five seconds for 30 seconds. The same
systemd service instance must stay active throughout. If the check fails,
the saved phase stays at `configured`. Inspect the server logs with
`sudo journalctl -u everyware.service`, fix the cause, and repeat the
original provision command to retry without reinstalling. Check Freenet
network participation separately.

The NixOS management, backup and multi-device enrollment commands do
not apply to this installation. For existing NixOS machines, follow
the [operator handbook](operations.md).

## Option B · Create a DigitalOcean Droplet

```sh
everyware provision --provider digitalocean --region ams3 --plan
```

Before the paid step, install and authenticate doctl. Prepare the
[private Everyware bootstrap image](digitalocean.md) in the requested
region. Set `DO_CONTEXT`, `DO_IMAGE_ID`, `DO_KEY_ID` and `DO_ADMIN_IP`
as described in the [operator guide](control-plane.md#provision-a-paid-server).
The key ID must match your local SSH identity. Use WireGuard tools locally
or supply a dedicated management public key with `--manager PATH.pub`.

```sh
everyware provision --provider digitalocean --region ams3
```

This can incur charges. The checked plan is 2 vCPU and 4 GiB with a
$24 monthly ceiling before extras. Use `--name` to override the default
`everyware-node` name and tag. The flow configures NixOS, WireGuard and
Freenet, checks the dashboard and waits for a peer connection. SSH stays
restricted at the provider firewall to the operator IPv4. UDP 51820 and
31337 are public. No customer or enrollment account is created. If your
public IP changes you will need console or management access to adjust
the provider rule.

## Verify and connect

Both paths default to `~/.ssh/id_ed25519`. Use `--identity PATH` to
select another key. When prompted, obtain the server fingerprint from
the provider console by running the following on the server.

```sh
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Paste the `SHA256:…` field only. Everyware compares it with the key
presented over the network and pins the verified key. For automation,
supply an independently verified `--fingerprint` and the exact
`--confirm` string from the plan. Keep the same identity and options
on retries.

Once the peer is ready, setup saves the pinned operator login locally.
No invitation is required.

```sh
everyware setup
everyware connect --check
everyware connect
```

Open http://127.0.0.1:7509/ or stop the tunnel and run
`everyware connect tributary` to start an installed app.

## Check progress

From another terminal using the same configuration directory, run
`everyware provision status`. Add `--json` for scripts. This reads the last
saved checkpoint and checks the local process lock. It can run while
provisioning is waiting for input. It never calls a provider or opens SSH.

A successful status command means the local report was readable. Check
`phase` for `ready`, then use `everyware connect --check` after setup to
confirm the tunnel and dashboard are reachable now. If an acquisition
was interrupted, check your provider account before trying again.

## Recovery

State lives under `$XDG_CONFIG_HOME/everyware/self-host`, defaulting
to `~/.config/everyware/self-host`. Protect this directory. It includes
public connection details and, for DigitalOcean with generated keys,
a private `management.key` file. Back it up securely.

Rerun the same provision command after checking an interruption.
An uncertain creation blocks automatic replay. Inspect the provider
console before resolving it. A partially installed systemd unit requires
manual inspection with `systemctl status everyware` and
`journalctl -u everyware`. No failed operation automatically deletes
a Droplet, removes state, or stops billing.

## Adding a provider

Add a trusted Python file to [scripts/providers](../scripts/providers/).
The filename becomes the provider name. Discovery, help and packaging
need no registry edits. Only the selected module loads. The simplest
adapter uses the shared systemd installer.

```python
"""Use a dedicated host from a local inventory."""
from provision_core import Plan, public_ip


def configure(parser):
    parser.add_argument("--address", required=True)


def plan(args):
    address = public_ip(args.address)
    return Plan(f"Install on {address}", {"name": address}, user="operator")


def acquire(job):
    return job.record["target"]["name"]
```

Save that as `inventory.py` and run
`./scripts/everyware provision --provider inventory --address "$VPS_IP" --plan`.
Rebuild the executable to include a new adapter.

- Keep `plan(args)` offline. Include a confirmation name and all immutable,
  non-secret selectors in the target dictionary. Never persist API tokens.
- Optional `preflight(job)` validates prerequisites before acquisition.
  `acquire(job)` returns the new public IPv4. For billable APIs, persist
  resource IDs with `job.checkpoint("created", id=...)` as soon as available.
- Optional `resume(job)` reconciles interrupted creation. Without it the
  workflow stops on ambiguous results. Never blindly repeat a paid operation.
- Optional `install(job)` replaces the systemd path for custom images.
  Use the pinned `remote` helper and verify health before returning.

Run `make unit` with a simulated provider. The test suite exercises
discovery, interrupted acquisition, SSH pinning and the setup handoff.

## After provisioning

A steady dashboard during the 30-second systemd check can precede neighbor
formation. For sustained evidence use docs/pilot.md on an authorized peer
with the operator exporter and management route. Missing metrics remain
unknown. The offline provision checkpoint never establishes app availability.
