# One customer per dedicated peer

This is an opt-in pilot configuration. The Frankfurt operator peer has
no customer account. Never assign it to a customer or reuse a previous
customer's data, transport identity, SSH host key or management keys.
Use a separately authorized clean host for each customer. The customer
can perform privileged Freenet operations on that entire peer, including
writes. SSH restrictions cannot make independent tenants safe on one API.
The provider and administrator still control the host and can access its data.

## Enroll

1. On the dedicated host configuration set `everyware.customerId = "demo";`
   using an opaque ID of 1–24 characters starting with a lowercase letter,
   followed by lowercase letters, digits or hyphens. Use the existing host
   deployment procedure. Verify operator access first. Customer access requires
   a route to SSH. No WireGuard management key is given to customers.
2. The customer generates a fresh key, chooses a passphrase and shares only
   the public file through an authenticated channel.

   ```sh
   ssh-keygen -t ed25519 -f ~/.ssh/everyware-demo
   ssh-keygen -lf ~/.ssh/everyware-demo.pub
   ssh-add ~/.ssh/everyware-demo
   ```

3. Compare the public fingerprint with the customer independently. From
   the operator machine with the assigned host pinned in known_hosts, run
   the following with the verified public file and the assigned IPv4.

   ```sh
   ssh -o StrictHostKeyChecking=yes operator@"$IP" sudo -n everyware-access grant ew-demo < demo.pub
   ```

   The grant accepts a single OpenSSH Ed25519 line. It strips comments,
   checks the key and refuses to overwrite an existing grant. Only the
   public key goes in the root-controlled /etc/everyware/keys directory.
   Keep it out of Git. No grant is created by deploying the module alone.

4. Supply the customer with the ID, IPv4 and the server's Ed25519 host public
   key over an authenticated channel. Verify its fingerprint separately.
   After verifying the supplied host key file, the customer runs

   ```sh
   install -d -m700 ~/.ssh
   printf '%s %s\n' "$IP" "$(cat ssh_host_ed25519_key.pub)" >> ~/.ssh/known_hosts
   everyware connect --customer demo --host "$IP"
   ```

   Open http://127.0.0.1:7509/ on a trusted device. Ctrl-C disconnects.
   Connect uses the customer's key and never falls back to the operator
   account in this mode. The server limits the SSH destination to
   127.0.0.1:7509. The customer controls their own local listener and
   must keep it private.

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
