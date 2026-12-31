# Everyware

Keep a Freenet node online while your laptop is closed. Run the node on
a dedicated Linux server, then use **Everyware Connect** on Linux to open
the dashboard or launch a local app through a private SSH tunnel.

[Download Connect](https://github.com/ducks/everyware/releases/latest) ·
[Website](https://everyware.getmoist.dev/) ·
[Operator handbook](docs/operations.md) · [Release notes](CHANGELOG.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screens/home-night.png">
  <img src="docs/screens/home-day.png" alt="Everyware overview showing the device, remote node and Freenet, with a local Connect diagnostic session.">
</picture>

## Start here

**Linux developer preview.** Self-hosting is available. Managed enrollment
is closed. You can inspect the client and run offline checks without a server.

| What you have | Where to begin |
| --- | --- |
| A fresh Debian or Ubuntu VPS, or a DigitalOcean account | [Provision a self-hosted peer](docs/provision.md). |
| A dedicated x86-64 NixOS server | [Set up a NixOS peer](docs/operations.md), then [configure operator access](#operator-access). |
| A pilot to rehearse locally | Run `make pilot-smoke` and follow docs/pilot.md. |
| An existing SSH login with local forwarding to the peer | [Save your SSH profile](#operator-access). |
| A private invitation | [Pair a device](docs/onboarding.md) after installing Connect. |

## Provision a VPS

The [20261229.1 release](https://github.com/ducks/everyware/releases/tag/20261229.1) includes [self-hosting](docs/provision.md).
Use the installed command below or substitute `./scripts/everyware` in a checkout.
Preview either path without contacting a provider or changing your profile.

```sh
everyware provision --provider digitalocean --region ams3 --plan
everyware provision --host "$VPS_IP" --user "$SSH_USER" --plan
```

After reviewing the prerequisites, omit `--plan` to confirm provisioning.
DigitalOcean creates a paid server from the private NixOS bootstrap image.
The existing-host path installs a systemd service on a dedicated Debian
or Ubuntu VPS. Confirm the host fingerprint from your provider console,
then run `everyware setup` and `everyware connect --check`.
Use `everyware provision status` to see the last local checkpoint and next step.
[Add a provider](docs/provision.md#adding-a-provider) with one Python module.

## Install Connect

Use Python 3.10+, OpenSSH and GNU coreutils on Linux. Download
[`everyware`](https://github.com/ducks/everyware/releases/latest/download/everyware),
[`LICENSE`](https://github.com/ducks/everyware/releases/latest/download/LICENSE)
and [`SHA256SUMS`](https://github.com/ducks/everyware/releases/latest/download/SHA256SUMS)
into the same directory. Verify the files before running the client.

```sh
sha256sum -c SHA256SUMS
install -Dm755 everyware ~/.local/bin/everyware
export PATH="$HOME/.local/bin:$PATH"
everyware --version
everyware doctor
```

From a checkout, you can instead run `make install-connect` or use
`./scripts/everyware` directly. Doctor reports a missing profile on a new
device and exits with status 1. It never contacts a server.

## Connect to your peer

If you have an invitation, follow the [device setup guide](docs/onboarding.md).
Paste the invitation at the hidden prompt and verify the server fingerprint
with your operator. Run setup once per device.

```sh
everyware setup
everyware connect --check
everyware connect
```

The check verifies the SSH tunnel and dashboard, then disconnects.
The last command keeps the tunnel open. Visit [your local dashboard](http://127.0.0.1:7509/)
and press Ctrl-C in the terminal when you're done. The remote peer stays up.
Only open the tunnel on a trusted device. Other local processes can use
the full Freenet API while it is open.

## Run a local app

Use `everyware connect [options] APP [args...]` to run an installed command
after the dashboard check passes. Put Everyware options before the command.
Everything after the command goes to the app, including `--help` and `--port`.
With no command, Connect keeps the tunnel open until you disconnect.

For example, with [Tributary](https://tributary.getmoist.dev/) and
`riverctl` on your PATH, check the WebSocket connection or open the client.

```sh
everyware connect tributary --doctor --probe
everyware connect tributary
```

Connect runs the command locally without a shell, sets `EVERYWARE_URL` to
the loopback dashboard URL and leaves the terminal available to the app.
Use a foreground command. When it exits, Connect closes the tunnel and
returns the command's exit status. If SSH drops after startup, Connect keeps
the app running and retries the same tunnel up to ten times. It waits 1, 2,
4, 8, 16, then 30 seconds between attempts. Each reconnect checks the dashboard.
The app must reconnect its own sockets. Connect never replays app commands.
Use `everyware connect --no-reconnect APP` to stop on the first drop.

Apps with their own endpoint settings need the same port as the tunnel.
For example, on an alternate port use

```sh
everyware connect --port 17509 tributary --doctor --probe \
  --node-url 'ws://127.0.0.1:17509/v1/contract/command?encodingProtocol=native'
```

## Operate a peer

Use the [operator control plane](docs/control-plane.md) to register a request,
provision a dedicated DigitalOcean peer, verify its host key and issue
an invitation. `scripts/control --help` lists the commands. Public signup
and billing remain closed.

![Local control plane example creating a request without ordering a server](site/assets/operator.png)

Start with the [operator handbook](docs/operations.md) and the
[architecture and trust model](docs/architecture.md). Each customer gets
a dedicated peer. The [access guide](docs/customer-access.md) covers
invitations, device enrollment and revocation.

- [Provider selection and cost assumptions](docs/vps-plan.md)
- [DigitalOcean bootstrap image and deployment](docs/digitalocean.md)
- [Pilot evidence and remaining launch checks](docs/validation.md)

### Operator access

Connect has no built-in destination. Invited customers run `everyware setup`
and paste a private invitation. Operators with an existing login can save
it explicitly. For an existing SSH login, verify the host key independently and add it
to your SSH known_hosts file. Substitute your own login and server IPv4
in this example. The example address is reserved for documentation.

```sh
everyware setup --host 192.0.2.40 --user operator --identity "$HOME/.ssh/id_ed25519"
everyware connect --check
```

If you manage the server from a configured Everyware checkout, use this
alternative to read the address from Nix. Run setup only once.

```sh
make install-connect
export PATH="$HOME/.local/bin:$PATH"
IP=$(scripts/host address)
everyware setup --host "$IP" --user operator --identity "$HOME/.ssh/id_ed25519"
```

For later sessions run `make connect` from the checkout or

```sh
everyware connect
```

After the connection check, visit [your dashboard](http://127.0.0.1:7509/).
Keep this terminal open. Ctrl-C closes the tunnel. Use a trusted
single-user machine because other local processes
can reach the privileged API while the tunnel is open.

Setup saves the address, login, identity path and pinning mode in
`$XDG_CONFIG_HOME/everyware/config.json` (default `~/.config/everyware/config.json`).
It refuses to overwrite an existing profile. Deployment and management
read the host address from the local Nix configuration independently of the Connect profile.
Load passphrase-protected keys into ssh-agent first. Never distribute
the operator identity to customers. It grants administrative access.

- Use `everyware connect --port 17509` if 7509 is busy.
- Use `--identity PATH` to select an authorized SSH key.
- For WireGuard, start [scripts/management](docs/operations.md#private-use-and-monitoring)
  in another terminal and use `everyware connect --wireguard`.
- Connect forwards only the dashboard and API. For metrics use
  `EVERYWARE_ACCESS=roaming scripts/peer tunnel` instead.

## Local checks

The [core CI workflow](.github/workflows/core.yml) runs unit tests,
verifies the packaged client and evaluates NixOS policy on pushes and
pull requests to main.

On x86-64 Linux use Nix with flakes, GNU Make, Bash, Python 3.12+, util-linux
with user/network namespaces enabled, WireGuard tools, curl, GnuPG 2 and
coreutils. Keep private files outside the checkout and Nix store.

```sh
make unit
make policy
make check
```

The default checks are offline. With an empty cache use `make check FLAGS=`
to allow dependency downloads. The flake sees Git-tracked sources. Policy
evaluates two NixOS system derivations with dummy inputs. The lab runs the
evaluated peer command with temporary directories and loopback addresses,
an explicit private gateway and network bootstrap disabled. It refuses any
other interface. No root, live peer, publication or system activation required.
It exercises the dashboard, connection parser, restart, cold export, rejection
of a bad digest and same-path recovery. A digest mismatch during this negative
test is expected.

A clean checkout has no deployment destination. Copy `hosts/example` to
`hosts/local` only for a new deployment and review both Nix files.
`make build` builds the configured host without activating it.
`scripts/host bundle` includes the two local Nix files for deployment.
Keep private keys and credentials out of them.

Run `make fixtures` with jq installed to build both dummy NixOS closures
without activation. These fixtures have no usable operator credentials.

For the additional NixOS integration test run `make vm` with a KVM-enabled
Nix builder. This can fetch build inputs. The guest boots without an
uplink and creates a client namespace on a virtual Ethernet pair. The
Freenet process uses isolated gateway mode. Test credentials are disposable.


## Versioning

Connect follows [DateVer](https://date-ver.com/) using the UTC release
date (`YYYYMMDD`). Add `.1`, `.2` and so on for further releases that day.
Development builds use `YYYYMMDD.dev.N`. The version travels with the
standalone script and is available via `everyware --version`.

Run `make package-connect` to build a standalone Linux client with
`LICENSE` and `SHA256SUMS` in `result-connect/<version>/`. From that directory, run
`sha256sum -c SHA256SUMS` to check the file. Preview builds are unsigned.
For distribution, share the expected digest through a trusted channel.

## License

Everyware's original source code is licensed under the
[GNU Affero General Public License, version 3 only](LICENSE)
(`AGPL-3.0-only`). This includes the Connect client, operator tools,
NixOS configuration, tests and website code.

The license excludes the supplied illustrations and logos under
`site/assets/` and the separately supplied webfonts. See the
[site asset notes](site/README.md#artwork-and-type). Third-party software
retains its own licenses.
