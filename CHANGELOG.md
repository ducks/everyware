# Everyware releases

## 20261229.1 · 29 December 2026

The Linux download now includes VPS provisioning and offline status.
Existing Connect profiles continue to work.

- Preview a paid DigitalOcean deployment with
  `everyware provision --provider digitalocean --region ams3 --plan`.
  This path needs the private NixOS bootstrap image and a doctl context.
- Bring a dedicated x86-64 Debian or Ubuntu VPS with
  `everyware provision --host "$VPS_IP" --user "$SSH_USER" --plan`.
- Run `everyware provision status` or `everyware provision status --json`
  to inspect local progress without making a provider request.
- After provisioning, run `everyware setup`, then `everyware connect --check`.

Read the [provisioning guide](https://github.com/ducks/everyware/blob/20261229.1/docs/provision.md)
before removing `--plan`. Provisioning enables a public Freenet peer.
DigitalOcean creation is billable. The new installers have been exercised
with simulated services. Managed enrollment remains closed.

Download `everyware`, `LICENSE` and `SHA256SUMS` into one directory.
Use Python 3.10+, OpenSSH and GNU coreutils on Linux.

```sh
sha256sum -c SHA256SUMS
install -Dm755 everyware ~/.local/bin/everyware
~/.local/bin/everyware provision status
```

The executable is a self-contained Python archive. The release is unsigned.
Verify the source of the files before installing.

## 20261229 · 29 December 2026

First public developer preview for Linux. Run a Freenet peer on a dedicated
NixOS server and reach it from a local browser or application.

- Save an existing SSH login or pair a device with a single-use invitation.
- Check local prerequisites with `everyware doctor` and verify the dashboard
  through a temporary tunnel with `everyware connect --check`.
- Run `everyware connect` for the dashboard or pass a local command such as
  `everyware connect tributary`. Connect retries a dropped tunnel up to
  ten times while keeping the app open.
- Configure a peer with the NixOS modules. The optional DigitalOcean
  control plane tracks requests, deployment, health and access revocation.

### Install

Download `everyware`, `LICENSE` and `SHA256SUMS` from this release into
one directory. Use Linux with Python 3.10+, OpenSSH and GNU coreutils.

```sh
sha256sum -c SHA256SUMS
install -Dm755 everyware ~/.local/bin/everyware
~/.local/bin/everyware --version
```

The files are unsigned. Checksums detect corruption. Verify their origin
before installation. See the [setup guide](https://everyware.getmoist.dev/how-it-works/)
and [operator handbook](https://github.com/ducks/everyware/blob/20261229/docs/operations.md).

### Limits

You need an existing peer or an operator invitation. Managed enrollment
is closed. Other processes on your computer can use the Freenet API
while connected. Apps must recover their own connections after a tunnel
interruption. The control plane has been tested with a simulated provider.
Actual provisioning costs money and requires operator confirmation.
