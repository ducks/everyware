# Pilot evidence and acceptance ledger

2026-12-28 · Everyware · x86-64 Linux · Freenet 1.0.0 · fdev 0.3.344

## Local evidence

Both upstream archives matched their pinned hashes. NixOS policy assertions
evaluate the bootstrap and peer variants. The generated peer firewall
contains WAN UDP 31337 and 51820 plus wg0 TCP 22, with no API or exporter
opening. Generated sshd settings require the operator key and prohibit root,
password and keyboard-interactive login. Both fixture closures built twice with identical output paths on the
same Nix store. This confirms reuse, not independent rebuild equivalence.
The initial fixture failed closed before host inputs were supplied.

The network-isolated NixOS VM loaded a host-encrypted WireGuard credential
and a configured peer. An internal client namespace on a veth simulated the
WAN. It reached the host by ICMP and failed to connect on TCP 22, 7509 and
9100. With disposable client keys provisioned inside the guest, the client
established WireGuard, authenticated as operator, ran sudo, failed root SSH
and fetched the dashboard through an SSH forward. A forced kill triggered
automatic systemd restart and successful fdev diagnostics via the loopback
exporter with unchanged transport identity. Diagnostics succeeded 11.16 s
after SIGKILL and about 9.75 s after a guest reboot was requested. The
post-reboot identity checksum also matched. The VM uses gateway mode without
a public uplink. The separate two-process test covers neighbor formation.

A new loopback-only user/network namespace ran a disposable gateway and one
peer. Diagnostics observed one neighbor, the dashboard returned HTTP success,
and a manual restart after SIGKILL recovered the same transport key. SIGTERM
exited cleanly. The GPG cold backup restored byte-for-byte into empty staging,
rejected the wrong digest and an occupied destination, and rejoined the
isolated gateway after removal of the original tree. A different absolute
path failed on startup. The successful restore reused the original path.
No live data, publication, real credentials or public peers were involved.

### DigitalOcean bootstrap image

On 2026-12-28 the local x86-64 BIOS image built with the locked
nixpkgs revision c6886d43ba48ee635b6fdd0959ce725b4d72efd2 and cloud-init
26.2. The tested artifact was 641,202,176 bytes with SHA-256
`3b6ad5f7d069c3d34a9b974242d74b193b7fdb2e26109e164a63a11c8cdd9a9a`.
Use the sibling SHA256SUMS for future builds. Do not assume bootloader
or filesystem timestamps reproduce this exact digest.

- QEMU reported no QCOW2 structural errors. The guest verified the hashes
  of its installed Nix store. The image booted from an overlay expanded
  from 4 to 8 GiB and grew the root filesystem.
- In a network namespace with no external interfaces, a synthetic
  ConfigDrive supplied a static IPv4 route and one ephemeral Ed25519 key.
  Operator SSH and sudo worked. Root SSH and another instance's key failed.
  Password authentication was disabled. User data did not run.
- Reboot preserved the host fingerprint and machine ID. A second fresh
  instance generated different values for both. An empty key list caused
  the SSH dependency to fail closed.
- No Freenet or DigitalOcean monitoring unit was installed. The pilot API,
  metrics and peer ports were absent. The bootstrap configuration allows
  SSH behind a separately provisioned cloud firewall until the handoff.

## Frankfurt bootstrap

On 2026-12-29 UTC DigitalOcean reported one active everyware-pilot
Droplet in fra1 using the private everyware-do-x86_64 image. The image
was matched by name, region and upload time. The provider metadata does
not independently attest the local digest. The selected Basic plan costs
$24/month before extras. The dedicated firewall reported success with
only TCP 22 from one operator /32 and UDP 51820 from IPv4. The assigned
address answered an SSH Ed25519 handshake. From the same operator source,
TCP 22 connected while TCP 7509 and 9100 timed out after five seconds.
Repeat after the services are installed and from outside management.
The operator subsequently selected roaming SSH. The saved host key
matched the initial scan. The guest metadata ID matched the Droplet ID,
sudo returned UID 0 and the root filesystem expanded to 79 GiB.
After verifying sshd settings, the cloud firewall was updated to allow
TCP 22 from all IPv4. A fresh operator key login succeeded. Root and
keyless operator logins failed. UDP 51820 remained the only other rule.
Console recovery and provider storage encryption remain pending.
The guest disk is unencrypted. Host-bound systemd credentials do not
protect against a provider with a full disk copy.

### Public pilot · 2026-12-29 UTC

The operator authorized network participation. A WireGuard client reached
SSH from 10.77.0.2 to 10.77.0.1 and verified sudo. DHCP on ens3 and ens4
and the ext4 nixos root label match the VPS. At 01:21:50 the dedicated
service started Freenet 1.0.0. It reached 22 connections within a minute.
Tunneled fdev later reported 27. The dashboard and two distinct app
iframe documents returned HTTP 200 through SSH over WireGuard. Atlas
returned 23,632 bytes titled Atlas and the Freenet site 42,406 bytes
titled Freenet. No browser execution, publication or signing was attempted.

The cloud firewall allows TCP 22 and UDP 51820 and 31337. TCP 22 connected
from the workstation while TCP 7509 and 9100 timed out. Both private services
listened only on 127.0.0.1. The running binary matched the pinned store path.
After tuning the exporter timeout for live diagnostics and enabling samples,
the local build and switched VPS both resolved to
`/nix/store/pz37dwn5gjk7v4xvslx7ns2nr65jxjgp-nixos-system-everyware-pilot-27.05.20261224.c6886d4`.

Early warmup windows include background network synchronization and metrics.
Memory is service cgroup usage at each endpoint. Disk includes all filesystem
changes. Traffic is the entire public NIC. CPU uses one core as 100%.

| Work | Seconds | CPU % | Memory bytes start / end | Disk Δ bytes | RX / TX bytes |
|---|---:|---:|---:|---:|---:|
| No dashboard requests | 25 | 102.7 | 162091008 / 203874304 | 13254656 | 13685842 / 1868707 |
| 20 dashboard requests | 36 | 112.8 | 203874304 / 275767296 | 27082752 | 16630800 / 8965419 |

These windows cannot establish idle cost or the incremental cost of a user.
Samples append every 30 seconds to the VPS file
`/var/lib/everyware-metrics/samples.promlog` with mode 0600 and a 32 MiB
guard. Collection ends 2027-01-05 01:30 UTC. The file remains for review.
The cutoff does not stop the peer or end provider charges. No remote write.
Use `sudo -n tail -27 /var/lib/everyware-metrics/samples.promlog` on the VPS.

### Capacity observations

One short synthetic run from `make check`. CPU is process time as a fraction
of one core, RSS sampled 20 times per window, disk is allocated peer-tree
growth, RX and TX cover the whole isolated loopback network including the
gateway and local HTTP. Results vary with machine and timing.

| Work | Seconds | CPU % | Mean / peak RSS bytes | Disk Δ bytes | RX / TX bytes |
|---|---:|---:|---:|---:|---:|
| Connected, no client traffic | 5.04 | 0.00 | 44,841,369 / 44,933,120 | 8,192 | 13,249 / 13,249 |
| 20 dashboard fetches | 5.17 | 0.39 | 47,154,790 / 47,554,560 | 4,096 | 3,160,609 / 3,160,609 |

The idle number is below process clock resolution. Neither window measures
sustained hosting, contract execution, real WAN load or VPS sizing. No
production density or viability conclusion follows.

## Pending acceptance on the designated environment

Record UTC windows, operator, host class, build path, version and aggregate
outcomes only. Require the approvals in the handbook before proceeding.

| # | Acceptance check | Pass evidence |
|---|---|---|
| 1 | Public bootstrap | Healthy diagnostics with sustained neighbors for 30 minutes and a successful network read. |
| 2 | Private client and administrator | Fresh authenticated WireGuard handshake, key-only operator login, sudo and tunneled fdev diagnostics. Reject unauthorized and root logins. |
| 3 | Application | Open an approved test app through the forwarded loopback API in a clean profile and verify expected state. Dashboard alone is insufficient. |
| 4 | Publication, separately authorized | Publish harmless static content and retrieve its returned address from a distinct authorized reader. |
| 5 | VPS reboot | From console reboot, recheck management, listeners, identity continuity and time to first neighbor. |
| 6 | VPS failure | During a maintenance window use `sudo systemctl kill -s SIGKILL everyware.service` once. Observe restart count increase, readiness, neighbors and data integrity. |
| 7 | Exposure | Check `ss -lntup`, host and provider rules. From a separate authorized external vantage test TCP 22, 7509 and 9100 on each assigned public family. Expect key-only SSH and no API or exporter connection. Check management API also needs forwarding. |
| 8 | Reproducibility | Repeat the same locked deployment, compare /run/current-system paths, access and persistent identity. Exercise rollback. |
| 9 | Recovery | Local synthetic restore passed. Repeat with authorized pilot backup in a fenced matching environment and verify local state, without running a duplicate identity publicly. |
| 10 | Capacity | Complete the sustained runs below, including restart and cold restore latency. |

For step 4 only, after approval, use the pinned client in an isolated
operator profile over the tunnel. Keep the signing key in encrypted storage
under ~/.config/freenet/website-keys. Check the directory contains only
the intended index.html. Publication may persist beyond node deletion.

```sh
umask 077
site=$(mktemp -d)
printf '%s\n' '<!doctype html><title>Everyware</title>Approved pilot check' > "$site/index.html"
fdev -a 127.0.0.1 -p 7509 network website init everyware-pilot
fdev -a 127.0.0.1 -p 7509 network website publish --key everyware-pilot "$site"
```

### Sustained experiment and economics

Scrape every 30 seconds. Allow an hour of warmup. Gather a full idle day,
then repeat three matched windows of approved app reads and bounded writes
with cool-downs, followed by a 72-hour mixed soak. Include reconnects,
cache growth and a failure drill. Report median, p95 and peaks for
`rate(everyware_cpu_seconds_total[5m])`, memory and connections. Record
disk slope per day, minimum free bytes, RX/TX counter increases, restart
changes and time to sustained recovery. Mark gaps and resets explicitly.
Compare disk to weekly cold state size and reserve space for Nix generations,
OS and restore staging. Stop on memory pressure, loss of access, low disk,
unexpected traffic charges or restart loops.

The $24/month plan excludes extras. Transfer billing remains unmeasured. For one peer monthly
cost equals plan plus IPv4, storage, encrypted backups, monitoring,
support and applicable taxes plus max(0, metered bytes minus included bytes)
times marginal byte price. At the configured continuous outbound UDP rate
alone, 30 days corresponds to 2.592 TB decimal. This is a budget scenario,
not a bill or a hard provider traffic ceiling. Include ingress if charged.
Do not amortize across unproven additional peers.

The [upstream topology description](https://freenet.org/build/manual/architecture/p2p-network/)
derives ring position from IP. Separate ports alone cannot establish
independent placement or failure domains. Same-IP acceptance, routing
diversity and anti-abuse behavior remain unverified. Stay at one peer per
public address until authorized topology tests and upstream review. Two
configured 2560 MiB ceilings already exceed 4 GiB before OS overhead.
Require separate state, UIDs, quotas, network isolation and measured
headroom under concurrent recovery before changing density.

## Commercial blockers

| Area | Required before accepting third parties |
|---|---|
| Isolation and access | Independent tenant security boundaries, authenticated provisioning, revocation, rate limits and independent penetration review. |
| Custody | Agree on operator/provider trust, user-held signing and recovery keys, audited emergency access, rotation and compromise drills. |
| Abuse and policy | Provider terms review, jurisdiction review, complaint intake, escalation, incident containment and lawful handling procedures. |
| Retention and exit | Consent, backup expiry, verified deletion including snapshots, clear limits on network removal, customer-specific export and migration drills. |
| Costs and billing | Measured unit economics, transparent transfer charges, spending controls, invoices and disputes. |
| Reliability and support | Funded on-call coverage, patch ownership, incident notices, recovery targets, restore drills and measured availability before making commitments. |

No multi-tenancy, billing, signup, SLA or extra infrastructure is authorized.

## Operator evidence map

Use docs/pilot.md for the exact procedure and command variables. Keep one
private record per check with UTC start/end, operator role, host class,
build path, release, evidence class, fields below and pass/fail/unrun.
Record numeric timings in seconds. Exclude raw responses, addresses,
identifiers, secrets and bodies. L = disposable VM or namespace, V =
approved dedicated VPS, C = independent authorized client. L rehearses
checks and never closes V or C rows. Earlier observations and BYOVPS
startup checks do not complete these windows.

| # | Environment and command | Required evidence and pass gate |
|---|---|---|
|1|V+C, scripts/peer tunnel, scripts/pilot doctor, scripts/pilot report|neighbor_seconds >= 1800 uninterrupted, diagnostics healthy and network_read verified independently of cache|
|2|V+C, scripts/management, wg show wg0 latest-handshakes, sudo -n id -u, fdev network diagnostics through forward|handshake_age fresh after login, uid zero, diagnostics successful, wrong key and root denied|
|3|C, scripts/pilot doctor --config "$CONFIG" --network, L make vm|application ok, expected revision and SHA-256 from exact approved destination in clean profile, browser state verified separately|
|4|V+C only after separate approval, website commands above and independent GET of returned destination|publication and reader_digest match, preserve exact public destination privately|
|5|V+C, console reboot and repeat 1–3, L make vm|identity unchanged, listeners and access restored, first_neighbor_s and sustained recovery recorded|
|6|L make vm, V maintenance procedure in row 6 above requires independent authorization|restart delta positive, identity and app intact, recovery_s recorded with neighbors|
|7|V+C, ss -lntup, sudo nft list ruleset, provider console and external checks above|family_results for every address, intended SSH policy and no direct API/exporter even on management|
|8|V, make build, scripts/peer create twice, readlink -f /run/current-system, scripts/peer rollback|same build_path on repeat, prior generation restored, access and identity preserved|
|9|L make lab, fenced replacement V, scripts/peer backup and restore per operations.md|trusted encrypted digest, identical identity and application state, cold_restore_s, single active copy|
|10|V+C, scripts/pilot start and report, provider meter and cold state inventory|phase coverage, resources, incidents, recovery, headroom and costs reviewed over all required windows above|

Keep every longer agreement and observation window in force. No commercial
gate changes. A seven-day sample is evidence for one operator only.

### Isolated pilot rehearsal · 2026-12-31 UTC

Automated lab operator, x86-64 Linux, Freenet 1.0.0 and the locked fdev.
Baseline at 474a08b passed 48 unit tests, namespace lab and NixOS VM.
The feature checkout ran `make check vm` on a clean source copy from
02:18:11 to 02:20:49 UTC. The VM derivation was
/nix/store/0x0h7a1qj01z1waxhmgw8y8clf4zsq00-vm-test-run-everyware-isolated.drv.
60 unit tests passed in this run. These are **L** observations only.

| Observation | Outcome |
|---|---|
| Separate laptop and desktop keys, sequential grants, wrong key, revoke, fresh operator sudo and desktop reconnection | Passed in VM. Each read A via restricted SSH. |
| Immediate GET after an acknowledged B update at the unchanged resource path | Failed freshness. Observed A. A separate isolated retry still observed A after ten seconds. |
| Forced service exit, automatic restart and identity comparison | Passed. B matched via operator SSH about 11.1 s after the kill request. |
| VM reboot | Identity and local B matched after reboot. No public neighbors were expected. |
| Encrypted replacement without another serving node | Identity and B matched. Cold round trip 0.99 s including 0.52 s startup in this small fixture run. |
| Synthetic collector and reporting | One completed 30 s slot in the timed smoke. Missing data and longer windows tested with synthetic input only. |

Observed SHA-256 for placeville/flood-1 at news/flood-1.html, checked
against examples/placeville/manifest.json at the same contract within
each run. Disposable contracts differ between labs.

- A closed the bridge. 6d2c321c123216baad1600439595864cb696b30ff9d7a9c3acecf8dec7a2a6b5
- B reopened the bridge. d951a2922d9331254357e34c34ac0a7801e073b311fb925f0e8505dc724ee78c

These byte comparisons establish neither an automatic refresh deadline nor
delivery to an independent network reader. No designated VPS, external
vantage, publication, billing or downstream test ran for this milestone.
The seven-day pilot is unstarted. All ten designated checks remain open.
