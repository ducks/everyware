# Everyware on DigitalOcean

Use `make do-help` or `make -f Makefile.do do-help` from the repository
root. The adapter uses GNU Make, Python 3.12+ and the installed `doctl`.
It manages one Droplet named and tagged with the explicit `DO_NAME`. The existing
[operator handbook](operations.md) covers the NixOS service and data.

## Offline checks

```sh
make do-plan DO_NAME=everyware-example DO_REGION=ams3
make do-test
make do-integration
```

The plan prints assumptions without contacting an account. The unit tests
mock CLI calls. The Linux integration test needs util-linux and unprivileged
user and network namespaces. It runs the installed CLI with a disposable
config and fake credentials against a loopback HTTP server, with no uplink.
It exercises firewall preparation, creation, inspection, SSH lockdown,
opening and closing the peer port, and deletion. It does not boot a cloud
image or verify provider enforcement.

## Decisions before using an account

The operator authorized one Frankfurt pilot and private bootstrap.
See the [live record](validation.md#frankfurt-bootstrap). Do not repeat
creation. Public participation was authorized. Publication remains pending.

**Policy review, 2026-12-28** — Eligible under the
[pilot decision rule](vps-plan.md#policy-decision-before-purchase).
I found no specific ban or advance permission requirement for a standard
Freenet peer in DigitalOcean's [acceptable use policy](https://www.digitalocean.com/legal/acceptable-use-policy)
or [terms](https://www.digitalocean.com/legal/terms-of-service-agreement).
The restriction on services similar to open proxies and Tor exits leaves
room for interpretation. This peer routes Freenet operations within the
network, provides no general internet exit and keeps its client API private.
Third-party content rights, abuse handling and shared resource limits still
apply. Reassess before opening client access to others.

Choose `DO_REGION` from the catalog and a dedicated lowercase `DO_NAME`.
There is no default target. Existing Droplets must match ID, name, tag and region.
The [Basic Droplet](https://www.digitalocean.com/pricing/droplets)
`s-2vcpu-4gb` has 2 shared vCPUs, 4 GiB RAM, 80 GiB disk and 4,000 GiB
outbound transfer. Its $24/month exceeds the original monthly target.
A seven-day run at $0.03571/hour costs about $6 before tax, image storage,
other resources and overages. The [prorated allowance](https://docs.digitalocean.com/platform/billing/bandwidth/)
is about 1,000 GiB for that week. The configured UDP rate alone corresponds
to about 563 GiB/week. Get explicit budget and transfer exceptions before
provisioning. Powering off does not end Droplet charges.

### Prepare the bootstrap image locally

```sh
make do-image
make do-image-check
```

The build uses the locked nixpkgs input, its DigitalOcean hardware profile
and NixOS disk builder. It needs an x86-64 Linux KVM builder and may fetch
dependencies from the Nix cache. The test also needs local KVM, QEMU with
user networking, xorriso, Python, OpenSSH and user/network namespaces.
It boots writable overlays in an empty namespace. Never boot the source
disk writable or upload a test overlay.

The artifact is `result-do/everyware-do-x86_64.qcow2`. The sibling
`SHA256SUMS` identifies the exact build. Retain the checksum with the
approved build revision. The image is a compressed QCOW2 with a 4 GiB
virtual BIOS/MBR disk and an auto-growing ext4 root. The build uses
store-backed staging to avoid filling a small temporary filesystem.
The pinned installer VM needs an extra zlib library for module loading.
The image expression supplies it only to that VM. Review both overrides
when updating nixpkgs. See [local image evidence](validation.md#digitalocean-bootstrap-image).
It has no guest disk encryption. Confirm provider encryption and the
recovery model against the [acquisition checklist](vps-plan.md) before
putting secrets or state on it.

The bootstrap configuration uses cloud-init for network configuration and
metadata, with ConfigDrive first and DigitalOcean as fallback. It excludes
NoCloud, user scripts, vendor scripts, password provisioning, root SSH,
the monitoring agent and Freenet. The only login is `operator`, with
passwordless sudo. Supply exactly one Ed25519 key. The boot service
validates that key and places it in /run for SSH. No usable metadata key
means no SSH. The console receives the generated SSH host fingerprint.
The bootstrap host allows TCP 22, so attach the source-restricted cloud
firewall at creation. Do not expose this image directly to the internet.

### Private import and handoff

After budget, provider and upload approval, follow the
[custom image upload instructions](https://docs.digitalocean.com/products/custom-images/how-to/upload/)
to import the QCOW2 directly from the operator's device as a **private**
image in the selected region. Use a descriptive name including the first
12 checksum characters. Record the returned numeric image ID and wait for
availability before preflight. This repository does not upload the image.
[DigitalOcean limits](https://docs.digitalocean.com/products/custom-images/details/limits/)
exclude IPv6 and UEFI on custom images. Import succeeded. Metadata delivery,
interface naming, console recovery and volume expansion remain pending.

Run `DO_CONTEXT=default make do-discover` after upload or manual creation.
This read-only check lists private custom images and candidate Droplets,
including unrelated machines using private custom images. Match the image ID
and region before proceeding. The standalone preflight blocks reuse of
the same image by a second Droplet. The [operator control plane](control-plane.md)
allows reuse for recorded siblings matched by context, Droplet ID and name.
Duplicate names and tags still block creation.

After provisioning, verify the host fingerprint via a trusted provider
channel before connecting as `operator`. Check `sudo -n id -u`, `lsblk`,
`ip -4 address`, `ip route`, `networkctl` and `df -h /`. Capture the actual
NIC, DNS and routes in the permanent host configuration. Preserve the BIOS
boot disk, root label and virtio drivers. Use the [handbook](operations.md)
from the administrative access check onward. Set the reviewed admin public
key explicitly in the local host configuration before switching. The permanent
configuration does not depend on cloud-init or the temporary /run key.
Keep a recovery path available through the first reboot.

### Read-only account checks

Use an existing named `doctl` context for the intended team. Keep API tokens
out of Make arguments, Git and shell history. Confirm the team and default
project independently. Keep output private. The following are templates
for the authorized operator.

```sh
export DO_CONTEXT=everyware
make do-catalog
export DO_REGION='<selected region slug>' DO_NAME='<dedicated name>'
export DO_IMAGE_ID='<private image ID>' DO_KEY_ID='<SSH key ID>'
export DO_ADMIN_IP='<operator public IPv4 without CIDR>'
make do-preflight
```

Catalog lists regions, the pilot size, user image metadata and SSH key
fingerprints. Preflight checks price, capacity, region, image metadata,
Ed25519 key type and duplicate Droplet names or tags. Compare the fingerprint
and image name to trusted records. Metadata cannot prove a working NixOS
installation. Reserve this tag and serialize all changes.

### Live provisioning and lockdown

Run each command separately after its corresponding approval. Confirmation
strings prevent mistakes and convey no authority. Never export DO_CONFIRM.

1. `make do-prepare DO_CONFIRM=prepare-$DO_NAME` creates the dedicated
   tag and [firewall](https://docs.digitalocean.com/reference/doctl/reference/compute/firewall/create/).
   It allows incoming IPv4 UDP 51820 and temporary TCP 22 from the operator
   /32, with TCP, UDP and ICMP egress. Verify the firewall has settled.
2. **Billable** — `make do-create DO_CONFIRM=create-$DO_NAME` rechecks
   the inputs and bootstrap firewall and creates one tagged Droplet. It
   disables the Droplet agent and requests no paid backups. Record the ID.
   Export `DO_ID` as that numeric ID and run `make do-status`. Verify the
   public address, firewall association, effective rules and pending changes.
   If a command times out, inspect the control panel before retrying. A tag,
   firewall or billable Droplet may already exist. No automatic cleanup runs.
3. Follow the handbook's private bootstrap. Replace the fixture hardware
   and public inputs. Keep `enablePeer = false`. Verify sudo before changing
   access and again in a fresh WireGuard SSH session. Keep rescue access open.
   For roaming SSH, after verifying operator-only public key
   authentication and disabled root login, use
   `make do-roam DO_CONFIRM=roam-$DO_ID` with the original DO_ADMIN_IP.
   This replaces the /32 with all IPv4 on TCP 22. Verify a fresh login.
   Keep `publicSSH = true` while roaming. Skip lockdown while roaming.
   For a future switch to WireGuard-only access set publicSSH to false.
   Run `make do-lock DO_CONFIRM=lock-$DO_ID` to remove the temporary cloud SSH
   rule. Retain the original DO_ADMIN_IP until then. Verify public TCP 22,
   7509 and 9100 are closed and management survives reboot.
4. With roaming SSH set `DO_ROAMING_SSH=1` on both peer targets. After separate public-network authorization run
   `make do-open-peer DO_CONFIRM=open-peer-$DO_ID`. This adds IPv4 UDP 31337
   only. Enable the NixOS peer separately as documented in the handbook.
   Run `make do-status` and the [acceptance checks](validation.md).
   Publication requires its own authorization.
5. For containment stop the peer, then run
   `make do-close-peer DO_CONFIRM=close-peer-$DO_ID`. Removing an inbound
   rule alone does not stop outbound participation. If the firewall has
   drifted or is shared, inspect it in the provider console. Verify all
   changes after propagation.
6. **Irreversible** — After verified export, retirement and explicit deletion
   approval, `make do-destroy DO_CONFIRM=destroy-$DO_ID` checks ID, name and
   tag and deletes only that Droplet. Verify its absence, review retained
   firewall, tag, image, snapshots and billing. Remove unused resources
   separately with approval. The dedicated tag must be retired before a
   fresh prepare.
