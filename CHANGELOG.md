# Everyware releases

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
