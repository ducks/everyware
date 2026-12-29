# One peer per trust boundary

The pilot targets an x86-64 NixOS machine with 2–4 vCPU, 4 GiB RAM, a
60–80 GB persistent SSD and directly assigned public IPv4. Native systemd
avoids a second network namespace and Docker UDP/NAT assumptions. Add a
separate host module for another provider or physical machine. Keep disks,
firmware, interface names and routes specific to that machine. The lab's
example GRUB disk is unsafe to assume on an actual VPS.

```text
Internet peers  <--- UDP 31337 ---> public IPv4   everyware.service
operator        ---> UDP 51820 ---> wg0 10.77.0.1
                                      SSH 22 from 10.77.0.2
                                        +-- loopback 7509 HTTP/WebSocket
                                        +-- loopback 9100 Prometheus
```

The Frankfurt pilot also accepts TCP 22 from any IPv4 for operator key
login across VPN reconnects. This exposes sshd to unsolicited traffic.
The default module restricts SSH to WireGuard. Bootstrap omits
31337. Keep provider firewall rules at least as restrictive on both families.
SSH may listen on wildcard sockets behind the firewall. No trusted LAN,
public API, hosted mode, forwarding router or public proxy. IPv6 host
connectivity can use provider RA or declared routes. This pilot pins peer
traffic to IPv4 and does not claim IPv6 peering.

## Integration and release contract

Reviewed local Berth `src/freenet.rs` (private loopback gateway, explicit
bootstrap bypass, fdev diagnostics) and `flake.nix`. Its launcher cannot
operate this public service as configured. Reused the matching archive
pins and count parser convention. Scrapyard's `src/hardware.rs` handles
hardware cards, Hatchery's `src/collect.rs` probes Linux hardware,
Yhteys' `src/publish.rs` handles signed publishing, and Tributary's
`src/direct.rs` handles application messaging. Keep inventory and apps
outside the privileged service. No LittleRack checkout was available to
verify an integration.

Reviewed [Freenet v1.0.0](https://github.com/freenet/freenet-core/releases/tag/v1.0.0),
[configuration](https://freenet.org/configuration/),
[remote access](https://freenet.org/build/manual/remote-access/) and
[upstream disclosure](https://freenet.org/about/faq/) on 2026-12-28.
The authoritative flags here are from the cached Linux musl binary
`freenet network --help`, build 7907b3fce619, paired with fdev 0.3.344.
Both tarball SHA-256 values matched the pins. A hash comparison to Berth
does not independently verify publisher signatures.

| Options tested in the isolated process | Intent and limits |
|---|---|
| network-address, network-port, public-network-address, public-network-port | Bind and advertise the same assigned address and 31337/UDP. The lab substitutes loopback. Keep release QUIC negotiation on the same port. |
| ws-api-address, ws-api-port | Explicit 127.0.0.1 and 7509 each boot. Never set allowed-source-cidrs, which can widen binding. |
| config-dir, data-dir, log-dir, log-level | Persistent private config and data, volatile error logs. Prepare directories first. |
| disable-auto-update, telemetry-enabled=false, otel-telemetry-enabled=false, enable-event-log=false | Pin the binary, disable both telemetry channels and event capture. Empty event files can still exist. |
| total-bandwidth-limit, max-hosting-disk | 1,000,000 B/s outbound UDP budget, 5 GiB hosting budget for state, WASM and compiled cache. No inbound or monthly ceiling. DB overhead, logs, secrets and OS are extra. |
| shutdown-drain-secs | Allow 30 seconds for client operations, SIGTERM with 90-second systemd deadline. |

Normal startup downloads the gateway index over HTTPS from freenet.org,
with upstream fallback behavior. Its contents are dynamic. The lab uses
`--skip-load-from-network` plus an explicit gateway and disposable
`--is-gateway` process. Never bypass protocol checks. Stop if the pinned
release is rejected. Recheck flags, bootstrap and wire compatibility before
every upgrade. Self-update would otherwise contact GitHub and install updates.
Manual pinning requires an operator to track security releases.

## Threats and residual trust

- **Public peers and hostile WASM.** A separate UID, protected filesystem,
  private devices and temp, no capabilities, 256 tasks, 150% CPU, 2304 MiB
  memory pressure threshold and 2560 MiB maximum limit damage. A runtime
  compromise can read all node data and use outbound networking. Keep the
  host dedicated. No hard data partition quota or DDoS protection is implied.
- **Client compromise.** Any local process or tunnel user reaching 7509 has
  full node privileges including delegate operations. Only the operator
  gets login access. Wheel and the provider console are root-equivalent.
  Pin SSH host keys, revoke both management keys after loss, and treat
  compromised application secrets as exposed. No third-party shells.
- **Metadata.** Peers observe addresses, keys and routing activity. DNS,
  gateway downloads and provider traffic accounting reveal timing and
  addresses. Opt-in dashboard telemetry would send public IP/port, public
  key, connections, contract keys, platform, version and timings over HTTPS
  to telemetry.freenet.org/v1/logs. The independent OTel exporter is also
  disabled. Never submit service reports or retain diagnostics output.
  Error logs can contain identifiers. Keep them in private runtime storage,
  suppress process output and core dumps, and inspect locally only.
- **Monitoring compromise.** The metrics UID has loopback access including
  the powerful client API. The parser discards raw diagnostics and omits
  unknown counts. Protect this code like the peer. No request logs, peer
  labels, contract IDs, payloads, users or application secrets in metrics.
- **Disk theft or operator access.** Node KEK and ciphertext coexist on disk.
  Require encrypted persistent volumes and protected provider snapshots.
  Host-bound systemd credentials protect WireGuard provisioning but cannot
  resist an attacker with the host key and disk. Export archives give their
  recipient control over the entire peer. Fence old instances before restore.
