# Seven-day operator pilot

This is a checkout tool for a single authorized NixOS peer. No timer, daemon,
installation or hosting signup is involved. The live pilot has **not started**.
Use the ledger in docs/validation.md and the policy, stop rules and decision
in docs/vps-plan.md. A local test cannot pass a designated-host check.

## Clean start without a host

Use Linux, Python 3.11+ with SQLite, Bash, make, OpenSSH and curl. From the
repository root run the following. No sibling checkout or credentials needed.

```sh
scripts/pilot --help
scripts/pilot doctor --json || test "$?" = 1
scripts/pilot fixture A --json
scripts/pilot fixture B --json
make pilot-test
python3 tests/pilot_smoke.py
make pilot-smoke
```

Expect eight skipped checks, two distinct verified hashes, then passing tests.
The short synthetic loopback server exercises A, a deliberate mismatch, B,
private receipt, storage and redaction. The quick variant stops after one
sample and credits zero complete intervals. The longer variant runs about
33 real seconds, requests a stop and reports one complete slot. Both remove
their own temporary files. If loopback is blocked run in a local Linux
environment allowing a temporary socket. No real Freenet claims follow.

For lint install Ruff and ShellCheck and run `make pilot-lint`. For the
integration tests use Nix with locked inputs cached, x86-64 Linux, KVM,
user and network namespaces, iproute2, WireGuard tools, GnuPG and GNU
coreutils. Use a fresh checkout without private host inputs. Follow
README.md for Nix prerequisites. On a cold store allow normal dependency
fetches before running the offline checks.

```sh
make check
make vm
```

The VM has no uplink. It runs a private gateway and exercises management
over WireGuard. A laptop key gets the sole manual grant. Revocation closes
its live forward, blocks a new login and leaves a fresh operator sudo login
working. A desktop key enrolls independently. The old key stays denied.
Both devices verify A over restricted SSH. The desktop repeats the read
after the SSH child is terminated and Connect reconnects. Desktop access
is revoked too. The guest updates to B, crashes the test peer once, checks
B locally and through operator SSH, then checks B and identity after reboot.
The two roles share a test namespace and use separate credentials in
sequence. This preserves the one-grant policy in docs/customer-access.md.
No provider rescue console or simultaneous multi-device access is inferred.

The namespace lab also exercises two-node recovery. Its separate standalone
gateway has no other node to refetch state from. It publishes A and updates
to B at the same destination. It reports the immediate read separately,
stops the process, checks the encrypted archive and restored bytes, moves
the original aside and starts the replacement at the original absolute path.
It requires identical transport identity and B. The cold round trip includes
disposable GPG key creation, archive checks and startup. On failure keep the
gate failed, inspect the failing assertion locally and repeat in a fresh lab.
Never run tests/placeville.sh against a deployed peer.

## Lighthouse Test handoff

Copy examples/placeville/ as a unit. It follows the two static site trees,
index and news resource layout of the Placeville example. This synthetic
bulletin uses logical ID `placeville/flood-1`. The manifest gives the exact
relative path and SHA-256 of the **unmodified resource bytes**, including
the final newline. Revision A closes the bridge and B reopens it. A next
project can verify both with Python alone.

```sh
cd examples/placeville
python3 - <<'PY'
from pathlib import Path
import hashlib, json
m = json.loads(Path("manifest.json").read_text())
for rev, expected in m["revisions"].items():
    body = (Path(rev.lower()) / m["path"]).read_bytes()
    assert hashlib.sha256(body).hexdigest() == expected
    print(m["id"], rev, expected)
PY
cd ../..
```

For an approved integration, hand over the exact contract path supplied by
the publisher through a private channel. Do not substitute a demo ID,
rewrite the path or infer a destination from a site title. Use the read
command below with the expected revision. It accepts only a loopback
forward and the precise contract resource path, follows no redirects and
requires HTTP 200 plus a known matching digest. The optional receipt is a
new private file with the exact destination, expected and observed revision,
recognized SHA-256, logical ID and UTC. Preserve unsuccessful receipts too.
A mismatched known revision is reported as observed and fails. An unrelated
body yields null revision and digest. A dashboard response, acknowledgment,
TCP connection or HTTP success alone proves no application state. A matched
read establishes bytes at that forward, possibly cached. It cannot attest
publisher identity, propagation, browser rendering or downstream consumption.

## Live launch, only with explicit approval

Do not reuse any historical host or sample file by default. Confirm the
designated machine, operator, access path, provider terms, budget, retention,
maintenance, application reads and exact UTC window first. Preserve the
existing session and console. Do the private Day 0 checks in docs/operations.md
and docs/vps-plan.md. Record rescue access and storage protection. Resolve any
conflict with existing monitoring. Do not change firewall rules, launch
public peers or enable a sampler on the server for this walkthrough.
Publication and each operational change need their own approval.
Keep fault injection in the disposable lab. Ledger row 6 remains pending
for the VPS unless a separate authorized maintenance exercise supplies it.

Use the reviewed local hosts/local configuration, pinned SSH host key and
existing management route. For the handbook wireproxy route, keep
`scripts/management` running in its own terminal if needed. In a second
terminal run `scripts/peer tunnel`. Use the already approved access mode
consistently, including the identity check. Abort on a port collision.
The API and exporter must be private loopback forwards to the same peer.
A stock BYOVPS host lacks this exporter and management setup. Its 30-second
startup check alone cannot satisfy this pilot.

In the operator terminal set DESTINATION to the exact approved
/v1/contract/web/CONTRACT/news/flood-1.html path with the real contract ID.
Set BACKUP to the absolute path of the latest trusted cold .gpg file.
Set EXPECTED to A or B. Use a secure storage location outside the checkout.
Keep the generated working directory path privately for other terminals.

```sh
umask 077
: "${DESTINATION:?approved contract resource required}" "${EXPECTED:?A or B}" "${BACKUP:?absolute backup path required}"
PILOT=$(mktemp -d "$HOME/everyware-pilot.XXXXXXXX")
export PILOT DESTINATION EXPECTED BACKUP
CONFIG="$PILOT/config.json"
STATE="$PILOT/state"
scripts/peer identity > "$PILOT/identity.sha256"
python3 - <<'PY'
import json, os
from pathlib import Path
d = Path(os.environ["PILOT"])
cfg = dict(api_port=7509, metrics_port=9100, destination=os.environ["DESTINATION"],
           expected=os.environ["EXPECTED"], identity_file=str(d/"identity.sha256"),
           backup_file=os.environ["BACKUP"], max_backup_hours=168,
           min_free_bytes=10737418240)
(d/"config.json").write_text(json.dumps(cfg))
PY
scripts/pilot read --network --config "$CONFIG" --receipt "$PILOT/first.json" --json
scripts/pilot doctor --network --config "$CONFIG" --json
```

Independently compare the private identity baseline to the original trusted
record or console checksum before relying on it. Never replace a mismatched
baseline to clear a failure. Backup age uses the mtime of a nonempty local
regular file and proves neither authenticity nor decryptability. Verify
the encrypted cold archive separately. The first positive neighbor
observation is still unknown for sustained readiness. Investigate any
other non-OK check before launch. Keep the expected resource fixed for a
run. Use separate approved test data for workload writes.

Start once in the foreground. The collector performs only observations,
including application GETs during active windows. Keep the workstation
awake. No persistent monitoring is installed.

```sh
scripts/pilot start --state "$STATE" --config "$CONFIG" --network
```

In another terminal set PILOT to the directory created above. Record start,
expected_finish and next_checkpoint from status in the private ledger.

```sh
STATE="$PILOT/state"
CONFIG="$PILOT/config.json"
scripts/pilot status --state "$STATE" --json
scripts/pilot doctor --state "$STATE" --config "$CONFIG" --network --json
scripts/pilot report --state "$STATE" --json
```

## UTC schedule

Hours are half-open offsets from start. All 168 hours have a role. Do
not run ad hoc application probes in idle or cooldown periods. Sampling
includes management and exporter overhead throughout.

| Hours | Work |
|---|---|
| 0–1 | Warm up. Verify 30 uninterrupted minutes of positive diagnostics, a distinct network read, clean browser and administration. |
| 1–25 | Full idle day with dashboard and app polling suppressed. |
| 25–29, 32–36, 39–43 | Three matched four-hour runs. Same build, resource, rate and client. One exact read per 30 s. With separate write approval repeat the same bounded synthetic operation once per hour on separate test state and count attempts, bytes and verified outcomes. |
| 29–32, 36–39, 43–46 | Three-hour cooldown after each matched run. |
| 46–48 | Review resource, policy and provider meter headroom without app probes. |
| 48–120 | 72 continuous hours mixed. Same read cadence, approved bounded writes, scheduled reconnects and cache growth observations. Mark a disposable failure rehearsal separately. Record workload counts and duration manually. |
| 120–144 | Review mixed results, meter, cold state size, restore space and incident timeline. Continue sampling. |
| 144–168 | Day 7 approved recovery and lifecycle checks, access verification and decision. Continue through the cutoff. |

Review meter and alerts daily. Preserve the five-minute diagnostic and
ten-minute memory alerts, restart alarms and disk reserve in docs/operations.md.
Pause at 80% projected allowance or any surprising charge. Stop on lost
access, exposure, compromise, complaint, restart loop, low disk or memory
pressure. Follow the operator incident plan and preserve administration.
Do not count skipped writes, missing time or lab drills as designated-host
acceptance. Repeat incomplete windows under fresh approval and preserve
longer requirements. No purchase, signup, SLA or additional density follows.

Mark the beginning immediately before each approved disruption and end after
observation. Valid labels are reboot, failure, restore, deploy, rollback,
reconnect and end. A mark performs no action and excludes no outage.
Keep the collector up during a planned forward interruption.

```sh
scripts/pilot mark reconnect --state "$STATE"
# Perform only the approved reconnect, then observe recovery.
scripts/pilot mark end --state "$STATE"
scripts/pilot stop --state "$STATE"
scripts/pilot status --state "$STATE" --json
```

## Recovery and command contract

Resume after a stop or crash with the identical start command, directory,
configuration and trusted target. Start cannot extend the original cutoff,
backfill missed slots or overwrite another active run. A changed target or
fixture requires a fresh directory. Stop requests take effect after the
current probe. Wait for the foreground process to exit before cleanup.
A stale status (over 60 seconds since the last sample) can indicate a dead
collector. Check its terminal, system clock, pinned login, forwards and
disk space. Never start a second writer or weaken host verification.
A clock step over three seconds relative to monotonic time stops collection.
Resolve clock issues before resuming. A backward resume before the last
sample is refused. Compare UTC and provider records across workstation
restarts since the monotonic reference is process-local.

Human output uses field/value lines, with checks grouped by name.
`--json` emits one schema 1 object. The doctor returns UTC at, status,
checks, metrics and neighbor_seconds, with backup_age_s and recognized
revision/sha256 when available. The worst check sets overall status.

| Status | Interpretation |
|---|---|
| ok | Verified within this check's scope |
| skipped | Unconfigured or disabled, including probes without --network |
| unknown | Missing evidence, invalid or stale metrics, unreadable baseline, or insufficient positive history |
| degraded | Zero neighbors, nonzero restart counter, stale backup or low headroom |
| failed | Confirmed inactive unit, identity mismatch, broken tunnel probe or failed exact read |

Doctor exits 0 only for all OK, 1 for incomplete or degraded, 3 for
failure. Read and fixture exit 0 on match and 3 on mismatch or unavailable
resource. Other commands return 0 on execution success. Usage, configuration,
clock or storage errors return 2. Ctrl-C returns 130. Doctor is read-only.
It compares the private transport checksum via scripts/peer, uses the
loopback exporter for service and fdev diagnostics and never launches
a tunnel. Time limits in seconds are 5 for identity, 2 for dashboard,
4 for bulletin and 14 for metrics. No redirects or proxies. Bodies are
capped at 64 KiB for app and metrics. The dashboard check reads status only.
Only recognized metrics and fixture digests are retained. A failed fdev
diagnostic is unknown connectivity. A zero from healthy diagnostics is
observed loss of neighbors. The recent doctor window uses at most 65
prior samples and resets on a gap, collector restart or changed service
restart counter.

## Reporting and costs

Use `scripts/pilot report --state "$STATE" --json` at each checkpoint.
A projection requires the following keys in a private JSON object at
$PILOT/rates.json. Replace all nulls with verified nonnegative amounts
in one currency, byte counts and a boolean. Omit the rates file entirely
when inputs are missing. Explicit zero means known zero.

```json
{
  "plan": null, "ipv4": null, "storage": null, "encrypted_backups": null,
  "monitoring": null, "support": null, "taxes": null,
  "included_bytes": null, "price_per_byte": null, "charge_ingress": null
}
```

```sh
scripts/pilot report --state "$STATE" --rates "$PILOT/rates.json" --json > "$PILOT/report.json"
```

* Use total and phases for coverage. Each completed 30-second UTC slot
  counts its observation once. A sample is a point estimate for that slot.
  Missing slots and unobserved checks give unknown_s. skipped_s is the
  intentionally omitted subset. partial_s and remaining_s get no credit.
  The stopped view freezes at stop time. Resume accounts for intervening
  gaps. At most 20,160 rows and 256 marks are stored in the private database.
* For each signal, coverage is observed / elapsed complete slots and
  uptime_observed is positive / observed. Null means no denominator.
  Peer requires active service and positive healthy diagnostics. A tunnel
  failure is a client outage and leaves peer health unknown without metrics.
  Application counts a wrong revision or unavailable GET as failed.
  Down intervals are consecutive negative slots, split by unknowns.
  Use down_s, outages, longest_outage_s and outage_s for duration estimates.
* Recovery latency starts at the first observed loss and ends after 1,800
  seconds of contiguous positive diagnostics, at least 61 observations
  at nominal cadence. Unknown intervals censor the episode. See recovered,
  unconfirmed and recovery_s. Disruptions also show first and sustained
  positive offsets until the next mark. A positive offset alone cannot
  prove a reboot happened. Capture actual console timing separately.
* Median, nearest-rank p95 and peak summarize service memory, connections
  and CPU percent of one core over ten consecutive 30-second deltas.
  Report disk growth from net changes per measured day and minimum free
  bytes on the state filesystem. Compare weekly cold archive size, Nix
  generations, OS and staging space. Review aggregate RX/TX, counter
  increases and reset counts. Deltas across missing samples, process
  restarts and decreasing counters are discarded. Resets hidden between
  samples may escape detection.
* One peer costs the sum of the seven monthly fixed inputs plus positive
  excess bytes times the marginal rate. Project 30 days from observed
  whole-interface TX bytes per measured second plus RX only if charged.
  Missing rates or no usable transfer interval leave the estimate absent.
  Check measured_s and phase mix before interpreting it. Reconcile with
  provider metering, tiers and billing periods. No density, SLA or invoice
  claim follows from these samples.

## Cleanup and decision

Keep the UTC summary and review all ten gates. Record omitted checks as
unrun. Verify report redaction and move only the authorized aggregate
record to approved storage. On expiry, with the collector stopped, use
`ls -la "$STATE"` to check ownership and contents. If this is the dedicated
pilot directory and the archive is approved, remove only its sampler file
with `rm -i -- "$STATE/pilot.sqlite"` then `rmdir -- "$STATE"`. If SQLite
side files remain, resolve the interrupted transaction first. Keep private
receipts and trusted recovery evidence under their separate retention
policy. Close only the test forwards you opened. Stopping collection
does not stop the peer or charges. No automated changes to management,
provider resources or archival data occur. Follow the Day 7 owner decision
in docs/vps-plan.md. Keep commercial onboarding closed.
