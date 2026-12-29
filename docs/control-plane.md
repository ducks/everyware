# Everyware operator control plane

`scripts/control` manages one dedicated DigitalOcean Droplet per customer
from a Linux operator workstation. It records requests locally. Public
signup, payments, automatic invitation delivery and cancellation are
still outside this workflow. Keep the operator CLI and state private.

## Register a request offline

Use a unique opaque ID of up to 24 lowercase letters, digits and hyphens,
beginning with a letter and ending with a letter or digit. This example
uses a sample ID and region.

```sh
scripts/control request demo ams3
scripts/control status
```

State lives in `~/.local/state/everyware-control` by default. Set
`--state DIRECTORY` before the command to use another private directory.
Keep a single authoritative directory on one workstation and back it up
securely. Use mode 0700. Local operations serialize with a file lock.
Records include addresses, provider IDs, public keys and the SSH identity
path. The controller never saves invitation contents or SSH private keys.
Treat the records as trusted operator input.

## Provision a paid server

Use Python 3.10+, OpenSSH, GNU tar, Bash and an authenticated doctl context.
Review the [DigitalOcean runbook](digitalocean.md) and approve the budget
before proceeding. Prepare the reviewed private bootstrap image and the
operator's Ed25519 key in the target account. The image must be available
in the requested region. Set these environment variables on your workstation.

| Variable | Value |
| --- | --- |
| `DO_CONTEXT` | Named doctl context, retained for subsequent operations |
| `DO_ADMIN_IP` | Current public IPv4 of the operator |
| `DO_IMAGE_ID` | Numeric ID of the approved private image |
| `DO_KEY_ID` | Numeric ID of the operator's Ed25519 public key |

The following command **creates billable infrastructure**. The current
preflight accepts only the reviewed 2 vCPU, 4 GiB plan up to $24/month
before extras. It creates a unique tag, source-restricted bootstrap SSH
rule and WireGuard firewall rule before requesting a Droplet. It verifies
the image, ID, address, dedicated tag and attached firewall.

```sh
scripts/control provision demo --confirm create-ew-demo
scripts/control status
```

The provider context must stay bound to the original account. A second
peer may share the bootstrap image with recorded peers in that context.
An unknown Droplet using the same image blocks creation. A public SSH
endpoint is needed for the customer. The initial firewall limits SSH
to the operator until activation.

## Verify and activate

Read the new server's ED25519 SHA256 fingerprint from its trusted provider
console. Prepare a unique WireGuard management key pair for this peer
and protect the private half separately. Supply only its public `.pub`
file. Load the operator SSH key in your agent if it needs a passphrase.
Use the actual Droplet ID shown by status in place of 44.

**Activation enables public key-only SSH on TCP 22 and public Freenet
participation on UDP 31337.** WireGuard listens on UDP 51820. Confirm
that this access policy is approved for this customer.

```sh
scripts/control activate demo --confirm activate-44 \
  --fingerprint "$CONSOLE_FINGERPRINT" \
  --identity "$HOME/.ssh/id_ed25519" --manager "$HOME/keys/demo-wg.pub"
```

The controller compares the operator identity with the provider key,
pins the console-verified host key, checks the expected ens3 interface
and nixos root label, and generates a host-encrypted WireGuard credential.
It builds a per-customer flake from the checkout and example hardware
without reading or writing `hosts/local`. Use a reviewed checkout.
It runs a NixOS test activation, verifies fresh operator access, switches
the generation and applies the public firewall changes. It checks the
services, WireGuard key, dashboard and at least one Freenet connection.
Check management connectivity separately before relying on it for recovery.

## Handoff and revocation

```sh
scripts/control health demo
scripts/control invite demo
```

Run invite only in a private terminal with session recording disabled.
The command checks the peer again and prints a single 15-minute bearer
credential. Follow the [customer handoff](customer-access.md) and
verify the server fingerprint independently. Issuing a replacement
invalidates an outstanding invitation. An enrolled device requires
revocation before a replacement can enroll. The local invited phase
records issuance only.

```sh
scripts/control revoke demo --confirm revoke-44
```

Revocation closes customer sessions and removes access. **Billing continues.**
Retirement and data export remain separate operator procedures.

## Interrupted operations

Run `scripts/control status` and compare the saved phase with provider
resources. Status is a local checkpoint. Use health for a live check.

- At `preparing` or `creating`, a provider request may have succeeded
  without returning an ID. The controller blocks automatic resubmission.
  Use `make do-discover` and the provider console to reconcile the account
  before repairing any state. Keep the original record.
- At `prepared` or `created`, rerun provision with the same confirmation
  after checking the firewall. A recorded Droplet ID is reused.
- From `awaiting-pin` through `configured`, check the console, SSH access,
  services and firewall before rerunning activate. The first verified
  pin and operator paths persist. A failed health check after opening
  the firewall leaves the server running and exposed under that policy.
  Investigate promptly. No invitation can be issued until activation succeeds.
- A host key mismatch or unexpected Droplet identity requires independent
  operator verification. Never bypass the check or recycle another customer's
  machine. No error path automatically destroys a server or its data.
