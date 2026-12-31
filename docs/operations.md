# Operator handbook

See the [bootstrap record](validation.md#frankfurt-bootstrap). Use a dedicated, authorized VPS. Do not use an existing host. Public participation and publication
require separate approval. Never put credentials, state or archives in Git
or pass secret material to Nix.

## Bootstrap without losing access

1. Record provider, region, plan, IPv4, IPv6, SSD persistence and encryption,
   console and rescue access. Verify UDP, transfer allowances and overages.
   Record the [published policy review](vps-plan.md#policy-decision-before-purchase)
   for peer routing, third-party storage and abuse handling. Follow any
   explicit restrictions and permission requirements.
2. From a fresh checkout run `cp -R hosts/example hosts/local` once.
   If `hosts/local` already exists, review it instead of copying over it.
   This ignored directory selects the operator target. Back it up privately.
   The two Nix files are copied to the Nix store and the server. Use only
   public configuration there. From the provider console or authorized installer, install stock NixOS
   with the verified disk layout. Do not format an existing volume. Save
   `nixos-generate-config --show-hardware-config` output, check root UUID,
   EFI/GRUB, NIC name, DHCP/static routes, MTU, DNS and clock. Replace
   `hosts/local/hardware.nix` including the correct boot loader. Match
   `system.stateVersion` to first install. Require public IPv4 on the NIC.
   Confirm the pinned unstable nixpkgs security posture before activation.
3. On the base system retain console and current access. Add operator with
   the reviewed public Ed25519 key and wheel in the existing configuration.
   Verify a fresh operator login and `sudo -n id -u` returning 0 before
   disabling the old path. If necessary use a temporary console-created
   WireGuard interface for this check. Verify the SSH host fingerprint
   against the console and pin it for 10.77.0.1 in known_hosts.
4. Generate the manager key on the authorized management device in its
   encrypted key store. On the VPS console as root generate the server
   credential once. Never transmit its private key.

```sh
umask 077
install -d -m700 /etc/credstore.encrypted
wg genkey | systemd-creds encrypt --with-key=host --name=wg.key - /etc/credstore.encrypted/wg.key
systemd-creds decrypt /etc/credstore.encrypted/wg.key - | wg pubkey
```

5. Configure the management device with address 10.77.0.2/32, server public
   key, endpoint VPS_IP:51820, AllowedIPs 10.77.0.1/32 and optional
   PersistentKeepalive 25. Check for route conflicts. Set `adminKey`,
   `managerKey` (client public key), `serverKey` (server public key), `interface` and `publicIPv4` in
   `hosts/local/default.nix`. Leave `enablePeer = false`. Allow WAN UDP
   51820 at the provider. Run `make check` and `make build` after review.
6. Transfer the tar stream from `scripts/host bundle` over the verified
   initial channel. Extract it into a fresh root-only directory on the host. From there, with console open,
   run `sudo nixos-rebuild test --flake "path:$PWD#peer"`. Remove any
   temporary wg0 before activation from console. Verify `wg show`, new
   tunnel login, sudo and the selected public SSH policy. If locked out, reboot
   into the untouched boot generation via console. Only after fresh access
   succeeds run `scripts/peer create` from the operator checkout to switch.
   Recheck after reboot. Keep the cloud SSH rule consistent with `publicSSH`.
7. After public network approval, allow UDP 31337 and set `enablePeer = true`.
   Review diffs, use `scripts/peer test` then `scripts/peer create`. Both can
   start the peer. Confirm version, sockets and neighbors. Deployment copies
   the reviewed files to a fresh root-only /var/tmp/everyware.* directory.
   Remove stale staging directories after checking their contents.

## Private use and monitoring

From the operator checkout use `EVERYWARE_ACCESS=roaming scripts/peer tunnel`
for SSH directly to the public IPv4. This uses the verified known_hosts
entry and ~/.ssh/id_ed25519. For SSH over WireGuard, run
`scripts/management` in one terminal and `scripts/peer tunnel` in another.
The first uses the pinned wireproxy and age packages. It decrypts
~/.config/everyware/manager.age with the operator SSH identity and binds
127.0.0.1:17722 to forward SSH over WireGuard without changing VPN routes.
Back up the encrypted client file separately from the SSH private key.
After server key rotation update the public `serverKey` in `hosts/local/default.nix`.
Use `EVERYWARE_ACCESS=native` only with a native wg0 and a verified
known_hosts entry for 10.77.0.1. Stop foreground clients with Ctrl-C.

Keep the tunnel on a trusted single-user device. Open
`http://127.0.0.1:7509/` in a separate browser profile. Configure SDKs for
the local endpoint, using the [upstream client](https://freenet.org/build/manual/typescript-sdk/)
and its normal authentication. For developer commands use
`nix shell .#fdev` then `fdev -a 127.0.0.1 -p 7509 network diagnostics`.
Inspect privately, never save the raw response. Close SSH when finished.
No direct binding to wg0 is needed.

Use [prometheus.yml](prometheus.yml) on the operator side, bind Prometheus
to loopback, retain pilot samples for seven days and disable remote write.
Inspect `curl -fsS http://127.0.0.1:9100/metrics`. Alert on missing scrapes,
diagnostics down or zero neighbors for five minutes, restart increase,
memory above 2 GiB for ten minutes or under 10 GiB free. Check
`scripts/peer inspect`, unit state, time, routing, UDP filtering, volume
and release compatibility. A failed diagnostic is unknown connectivity.
Check for counter resets after manual stops and reboots. CPU and memory
are service cgroup values. Disk is the /var/lib filesystem and network is
the entire WAN NIC, including management. Keep state on that filesystem.
The version label identifies the pinned package. Confirm the running
executable via /proc/MainPID/exe and its version after switches.

## Lifecycle and data

Run one change at a time. Commands target operator@10.77.0.1 and require
a pinned host key. Stop/start are runtime operations. Boot normally starts
the peer. Five failures in 300 seconds can trip the start limit. Diagnose
before `sudo systemctl reset-failed everyware` and restart.

```sh
scripts/peer inspect
scripts/peer stop
scripts/peer start
scripts/peer restart
scripts/peer backup "$VERIFIED_GPG_FINGERPRINT" /secure/pilot.gpg
scripts/peer export "$VERIFIED_OWNER_FINGERPRINT" /secure/transfer.gpg
scripts/peer restore /secure/pilot.gpg "$TRUSTED_SHA256"
```

- Backup and export stop the peer and **leave it stopped**. They use
  identical portable cold tar streams of config/ and data/ over SSH.
  GPG encrypts locally to a verified 40-hex fingerprint already in the
  operator keyring. Require a private destination outside the checkout.
  Keep the successful digest, flake revision, original path and version
  in a separate authenticated record. Encryption alone cannot establish
  who made a backup. Test decryption before retirement and restart
  explicitly if continuing service. Keep the decryption key off the VPS.
- The archive includes transport identity, node KEK, delegate state and
  secrets, database and hosted/cache files. A recipient can impersonate
  the entire pilot. Never hand this archive to an unrelated user. Preserve
  the entire database because cached and locally important state can mix.
  Compiled code can be regenerated. Logs, OS credentials, browser storage
  and external signing keys are outside this format. Preserve client-side
  identities and website keys separately with owner-controlled encryption.
- For restore, fence the original. Provision a clean matching version with
  `enablePeer = true; autoStart = false;` and WAN peer traffic blocked.
  Verify inactive service and empty /var/lib/everyware. Restore there
  using the trusted digest. The helper runs as everyware, rejects links,
  traversal and populated targets. On interruption quarantine partial state
  before retrying. Verify permissions, identity and config privately.
  Keep the same absolute paths. Review address changes and gateway config.
  After approval restore connectivity, start, verify and re-enable autostart.
  For independent operation decrypt to a private directory on an isolated
  machine and use the same upstream executable, ownership, paths and flags.
  Regenerate WireGuard credentials per host.
- Upgrade after a verified cold backup. Update both release URLs/hashes,
  verify upstream signatures and CLI help, review migrations, re-run
  `make check`, then `scripts/peer upgrade`. Keep the last working generation.
  For compatible state use `scripts/peer rollback` and verify the generation.
  For incompatible formats block traffic, stop and quarantine changed state,
  restore the prior snapshot under the old version with autostart off before
  allowing startup. Boot the old generation via console if SSH fails.
  A system rollback alone does not revert data.
- Delete only after export acceptance. Stop, switch with enablePeer false,
  remove provider UDP 31337, verify the unit is gone and run
  `scripts/peer delete` with a confirmation argument formed from `ERASE-`,
  the verified public IPv4 address and `-STATE`. Retire stale generations,
  snapshots, archives, SSH and WireGuard access under an agreed schedule.
  File removal does not guarantee SSD erasure or remove published replicas.

## Operator measurement

See docs/pilot.md for the opt-in foreground collector, exact application
read and recovery procedure. Run `scripts/pilot doctor --help` from the
checkout. The private `scripts/peer identity` comparison uses the current
pinned management route. Keep its output out of logs and reports.
