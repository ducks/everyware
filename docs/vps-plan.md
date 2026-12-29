# Everyware first VPS plan

Reviewed 2026-12-28 · Moist Infrastructure · **DigitalOcean selected for the short pilot**

One Frankfurt Basic Droplet is running under the approved $24/month
exception to the original $5–15 target. See the [bootstrap record](validation.md#frankfurt-bootstrap).
The comparison below remains useful for longer-term operation. No
additional purchases, DNS changes, public participation or publication
are authorized by this plan.

## Shortlist

DigitalOcean was selected for the short pilot. Its $24 monthly rate
and 4,000 GiB transfer allowance require exceptions to the targets below.
See the [DigitalOcean workflow](digitalocean.md) for the seven-day estimate,
custom image prerequisites and policy checks.

Prices are planning estimates. Save a dated checkout quote before ordering.
The tax bases differ. Compare the actual total in the account's currency.

| Candidate | x86 vCPU / RAM / persistent disk | Transfer | Indicative monthly price and decision |
|---|---|---|---|
| [netcup VPS 500 G12.5](https://www.netcup.com/en/server/vps), EU without a location preference | 2 / 4 GB / 64 GB SSD | Traffic included, subject to throttling | €9.50 including 19% VAT for one month. Confirm the 1M selector, dual stack, renewal and cancellation deadline. |
| [Hetzner CX33](https://www.hetzner.com/cloud/cost-optimized/), Nuremberg or Helsinki | 4 / 8 GB / 80 GB | 20 TB/month EU | About $10.59 including IPv4 before tax. Listed unavailable when checked. Consider if restocked and approved. Record the extra RAM and keep service limits unchanged. |
| [Hetzner CPX22](https://www.hetzner.com/cloud-made-in-germany/), Helsinki or Germany | 2 / 4 GB / 80 GB | 20 TB/month EU | About €16.99 in Helsinki or €19.99 in Germany including IPv4 before tax. Outside the target. Do not substitute automatically. |

- **netcup** — The [configurator](https://www.netcup.com/de/server/vps/vps-500-g12.5-24m-eu)
  opens on a longer term. Its €7.03 base plus €2.47 for one month gives
  €9.50. IPv4 plus IPv6 is listed at no surcharge. The published throttle
  is 200 Mbit/s above 2 TB over the preceding 24 hours. Confirm the same
  rule on the exact one-month offer. Use the remote console and
  [custom DVD upload](https://www.netcup.com/en/helpcenter/documentation/server/media)
  for a verified NixOS x86-64 ISO. Detach it before booting from disk.
- **Hetzner** — The official pages confirmed specs but did not render
  numerical prices in the research view. Estimates use a
  [22 December price capture](https://serverbudget.com/hetzner-pricing).
  Check [Primary IP billing](https://docs.hetzner.com/cloud/billing/faq/),
  [outbound traffic accounting](https://docs.hetzner.com/robot/general/traffic/)
  and the actual hourly rate, prorated allowance and excess price in the
  chosen location. Avoid double-counting IPv4. Confirm console access and
  [ISO availability and gateway setup](https://docs.hetzner.com/cloud/servers/iso-installation-gateway/)
  before ordering. Request custom media if the NixOS release is missing.

## Policy decision before purchase

For this pilot, treat the workload as eligible unless an applicable term
prohibits it or requires prior permission. Check restrictions on behavior
even when the terms do not name Freenet. A support ticket is optional.

The main risk is automatic storage and redistribution of third-party state.
Private access to the client API does not make the peer traffic private.

- [netcup terms](https://www.netcup.com/en/terms-and-conditions) restrict
  storage and distribution of several types of content, including unauthorized
  copyrighted material, and assign responsibility to the customer. Review how
  those rules and [abuse notices](https://www.netcup.com/en/helpcenter/documentation/security/abuse-notices)
  apply when the operator does not select every object.
- [Hetzner cloud rules](https://www.hetzner.com/legal/cloud-server/) prohibit
  scanning foreign systems, spoofing and mining. Its
  [general terms](https://www.hetzner.com/legal/terms-and-conditions/) also
  address abuse, third-party rights and off-server backups.
- [DigitalOcean assessment](digitalocean.md#decisions-before-using-an-account)
  covers the standard peer, the network-service restriction and content risk.

Record the dated terms, any applicable restrictions and the abuse response
procedure. Reassess if the workload or terms change.

## Order checklist

- [ ] Owner approves the region, one-month maximum
      initial commitment, renewal date and total cost. Include setup, taxes,
      IPs, mandatory add-ons, off-host backup storage and excess transfer.
      No paid extras or longer term without separate approval.
- [ ] Confirm 2–4 x86-64 vCPU, 4 GB RAM baseline, 60–80 GB persistent SSD,
      encryption at rest, KVM or equivalent, independent recovery console,
      rescue boot and verified NixOS media. Check key recovery across reboot.
- [ ] Confirm a unique public IPv4 assigned to the NIC, IPv6 where available,
      UDP 51820 and 31337 both ways, and at least 5 TB/month or an equivalent
      flat rate. Document any UDP flood controls, shaping and overage alerts.
- [ ] Owner supplies access via a private channel. Record the asset ID,
      actual firmware, disk UUIDs, NIC, routes, addresses and console-verified
      SSH fingerprint privately. Keep passwords and private keys out of Git.

At the configured UDP rate, sustained sending would account for 86.4 GB/day,
604.8 GB/week or 2.592 TB per 30 days in decimal units. Other traffic and
provider accounting can increase the bill. Review the provider meter daily.
Pause if projected use reaches 80% of the allowance or a charge is unexpected.
Budget the full month for netcup even if the test ends after seven days.

## Deployment and seven-day acceptance

See the [live ledger](validation.md#frankfurt-bootstrap) for completed checks. Use only the designated new VPS. Follow the
[operator handbook](operations.md) for commands and the
[validation ledger](validation.md) for all ten acceptance tests.

| Window | Work and evidence required to proceed |
|---|---|
| Day 0, private bootstrap | Replace fixture hardware, address and public keys. Run `make check`, `make vm` and `make build`. Keep the console open and peer disabled. Verify operator login and sudo before hardening. Test WireGuard, fresh SSH, reboot, rollback and key-only WAN SSH. |
| Day 1, after network authorization | Allow WAN UDP 31337 alongside 51820. Activate one peer. Verify neighbors for 30 minutes, network read, tunneled browser and fdev access. Confirm TCP 22 requires a key and TCP 7509 and 9100 are unreachable on every public address from an authorized external client. Warm up for one hour and start a 24-hour idle baseline. |
| Days 2–3 | Complete idle sampling. Run three matched application windows with cooldowns. Publish harmless test content only with separate approval and verify from an independent authorized reader. Mark omitted tests pending. |
| Days 3–6 | Run 72 continuous hours of mixed load. Scrape aggregates every 30 seconds. Record CPU, memory, disk slope, WAN totals, neighbors, diagnostics, restarts and release. Compare with provider metering. |
| Day 7 | Verify encrypted export and isolated restore with the original fenced. Exercise SIGKILL recovery, reboot, identical redeployment and rollback. Check identity and private access after each. Record recovery times and projected monthly cost. |

**Stop immediately** on API exposure, suspected key compromise, provider
complaint, access loss, repeated crashes or unsafe resource pressure. Block
peer traffic at the provider or console, stop the unit and keep management
access for investigation. Preserve only necessary operational evidence.

**Decision at day seven** — Continue one peer only if all ten checks pass,
the owner accepts measured costs, the workload remains within the terms and no
unresolved security or recovery issue remains. Otherwise record blockers
and keep the peer offline pending a decision. A single pilot cannot justify
tenant hosting or additional purchases.

If retiring, verify the encrypted export and obtain owner approval before
deletion. Cancel the contract or delete billable resources including retained
IPs and snapshots. Confirm the final invoice. Powering off alone may still
incur charges.
