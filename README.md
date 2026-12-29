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

For a dedicated customer peer, follow [customer enrollment and revocation](docs/customer-access.md).
Use `everyware connect --customer ID --host IPv4` with the assigned key.

From the checkout run `make connect` or install the standalone command
with Python 3.10+, GNU Make, GNU install and OpenSSH on Linux.

```sh
make install-connect
export PATH="$HOME/.local/bin:$PATH"
everyware connect
```

After the connection check, visit [your dashboard](http://127.0.0.1:7509/).
Keep this terminal open. Ctrl-C closes the tunnel. Connect never launches a
browser. Use a trusted single-user machine because other local processes
can reach the privileged API while the tunnel is open.

By default Connect targets the Frankfurt pilot. It requires the operator SSH key
and an independently verified host entry for 192.0.2.10 in known_hosts.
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
