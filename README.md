# Everyware

Keep a Freenet peer running when your laptop is closed. Everyware Connect
opens a private SSH tunnel from your machine to the peer. Use the dashboard
in a browser or run a local app through the same connection.

**Developer preview for Linux.** Hosted enrollment is closed. You can try
the client checks without an invitation. Connecting requires a provisioned
peer and either an invitation or an existing SSH login.

## Try Connect

From this checkout, with Python 3.10+ and OpenSSH installed, run

```sh
./scripts/everyware --version
./scripts/everyware --help
./scripts/everyware doctor
```

The offline check reports a missing profile on a new device. It never
contacts a server. To install the standalone script in `~/.local/bin`, run
`make install-connect` and make sure that directory is on your PATH.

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
it explicitly. From the operator checkout with Python 3.10+, GNU Make,
GNU install, Nix and OpenSSH on Linux, run the following once.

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

Existing SSH logins require a verified entry in your SSH known_hosts file.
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
