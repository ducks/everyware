# Everyware

*Hosting for a web that doesn't need hosting.*

A single-operator Freenet infrastructure pilot for Moist Infrastructure. The
peer runs upstream software with no Everyware dependency in the application
protocol. The [Frankfurt pilot](docs/validation.md#frankfurt-bootstrap)
runs Freenet 1.0.0 on the public network. The API and exporter are private.
No signup, billing or service commitment.

- [VPS shortlist, purchase checks and seven-day pilot](docs/vps-plan.md)
- [DigitalOcean Makefile and operator workflow](docs/digitalocean.md)
- [Build and boot-test the DigitalOcean image](docs/digitalocean.md#prepare-the-bootstrap-image-locally)
- [Architecture, upstream review and threats](docs/architecture.md)
- [Bootstrap, deployment, recovery and export](docs/operations.md)
- [Validation ledger, resource evidence and readiness](docs/validation.md)

## Everyware Connect

**Invited customers** — [Set up Connect and open your first Freenet app](docs/onboarding.md).
Returning users can jump to [Connect again](docs/onboarding.md#connect-again).

**Operators** — [Enroll or revoke a customer](docs/customer-access.md).

### Run a local app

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
returns the command's exit status. If SSH drops, Connect stops the command.

Apps with their own endpoint settings need the same port as the tunnel.
For example, on an alternate port use

```sh
everyware connect --port 17509 tributary --doctor --probe \
  --node-url 'ws://127.0.0.1:17509/v1/contract/command?encodingProtocol=native'
```

### Operator access

Connect has no built-in destination. Invited customers run `everyware setup`
and paste a private invitation. Operators with an existing login can save
it explicitly. From the operator checkout with Python 3.10+, GNU Make,
GNU install, Nix and OpenSSH on Linux, run the following once.

```sh
make install-connect
export PATH="$HOME/.local/bin:$PATH"
IP=$(nix --extra-experimental-features 'nix-command flakes' eval --offline --raw .#nixosConfigurations.pilot.config.everyware.publicIPv4)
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

Existing SSH logins require a verified entry in your SSH known_hosts file.
Setup saves the address, login, identity path and pinning mode in
`$XDG_CONFIG_HOME/everyware/config.json` (default `~/.config/everyware/config.json`).
It refuses to overwrite an existing profile. Deployment and management
read the pilot address from Nix independently of the Connect profile.
Load passphrase-protected keys into ssh-agent first. Never distribute
the operator identity to customers. It grants administrative access.

- Use `everyware connect --port 17509` if 7509 is busy.
- Use `--identity PATH` to select an authorized SSH key.
- For WireGuard, start [scripts/management](docs/operations.md#private-use-and-monitoring)
  in another terminal and use `everyware connect --wireguard`.
- Connect forwards only the dashboard and API. For metrics use
  `EVERYWARE_ACCESS=roaming scripts/peer tunnel` instead.

## Local checks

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

The checked-in pilot targets the live Frankfurt VPS. `make build` builds the configured host
without activating it. Never run the remote lifecycle tool against a local
machine or an existing host. Reserve it for the authorized pilot after bootstrap.

Run `make fixtures` with jq installed to build both dummy NixOS closures
without activation. These fixtures have no usable operator credentials.

For the additional NixOS integration test run `make vm` with a KVM-enabled
Nix builder. This can fetch build inputs. The guest boots without an
uplink and creates a client namespace on a virtual Ethernet pair. The
Freenet process uses isolated gateway mode. Test credentials are disposable.
