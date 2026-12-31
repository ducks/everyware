# One customer per dedicated peer

This is an opt-in pilot configuration. The Frankfurt operator peer has
no customer account. Never assign it to a customer or reuse a previous
customer's data, transport identity, SSH host key or management keys.
Use a separately authorized clean host for each customer. The customer
can perform privileged Freenet operations on that entire peer, including
writes. SSH restrictions cannot make independent tenants safe on one API.
The provider and administrator still control the host and can access its data.

## Customer handoff

Send the [customer guide](onboarding.md) with the standalone `scripts/everyware`
file and a private invitation. Confirm the assigned ID and dedicated host IPv4.
Provide the output of `sha256sum scripts/everyware` and the server fingerprint
from `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` over a second
verified channel. Agree on how to request urgent revocation.
Never send the operator key, WireGuard credentials or a host private key.

## Enroll

1. On the dedicated host configuration set `everyware.customerId = "demo";`
   using an opaque ID of 1–24 characters starting with a lowercase letter,
   followed by lowercase letters, digits or hyphens. Use the existing host
   deployment procedure. Verify operator access first. Customer access requires
   a route to SSH. No WireGuard management key is given to customers.
2. On the dedicated server issue one invitation. Use a private terminal
   without session recording. The single output line is a bearer credential.

   ```sh
   sudo -n everyware-access invite ew-demo
   ```

3. Deliver the entire line privately over an authenticated encrypted channel.
   Anyone with it can claim the peer for 15 minutes. The customer runs
   `everyware setup`, verifies the fingerprint independently and chooses
   a key passphrase. Confirm that `everyware connect` opens the dashboard.
   Never request their device private key or passphrase.

## How enrollment works

The invitation contains the peer IPv4, assigned account, SSH host public key
and a temporary Ed25519 credential. OpenSSH restricts that credential to a
forced registration command on `everyware-enroll`. The account has no SSH
forwarding or terminal. Its only sudo permission is redemption for this
peer's configured account. The command validates the pending invitation
and expiry under a lock, installs one device public key and invalidates
the invitation. A fresh invitation replaces a pending one. Reboot or
revocation cancels pending invitations. An existing grant blocks issuance.

No additional port or enrollment service is required. Without a customer ID,
the enrollment account and helper are absent. Keep the customer ID stable
until you revoke the grant. For manual recovery with a verified public key,
`sudo -n everyware-access grant ew-demo < device.pub` also cancels pending
invitations. The customer can save an existing login using
`everyware setup --host "$IP" --customer demo --identity "$KEY"` after
independently pinning the server in their SSH known_hosts file.

## Revoke or rotate

On the assigned server as operator, before removing or changing the ID, run

```sh
sudo -n everyware-access revoke ew-demo
```

This removes the key, then terminates processes owned by that dedicated
account to close existing forwarding sessions. Verify disconnection, check
for surviving processes and confirm a fresh login fails. For rotation
repeat enrollment with a new key. For retirement remove the ID and redeploy.
Recheck after restoring any machine image since it may contain stale grants.
Revocation does not erase peer data or undo network operations.

## Verify locally

`make unit` checks client argument handling and `make vm` uses a disposable
key and isolated SSH server. The policy uses OpenSSH
[Match, MaxSessions and PermitOpen](https://man.openbsd.org/sshd_config).

The disposable laptop-to-desktop rotation in `make vm` verifies the
Placeville bulletin over each forward, reconnects after interruption,
rejects the revoked key and checks independent emergency operator access.
See docs/pilot.md. Never enroll test devices on an existing customer peer.
