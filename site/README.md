# Everyware website

From the repository root, use Python 3.10+ and GNU Make.

```sh
make site
make site-test
make site-preview
```

Open http://127.0.0.1:8731/ or set `PORT` for a different loopback port.
Only `result-site/public/` is the generated web root. The server delivers
directory indexes and the custom error page with HTTP 404. Static hosting
at the domain root needs the same behavior. No catch-all rewrite.

## Artwork and type

Use Vault Alarm for headings, header links, the wordmark and the featured price. Atkinson
Hyperlegible carries body text and actions. Berkeley Mono marks
section numbers, diagram labels, pricing units, terms and footer metadata.
Use the `metadata` class for additional inline labels.

The two station WebPs, Stack and flow SVGs come from the supplied kit.
The build embeds the flow drawing in the HTML and uses CSS to select a
single station illustration per theme. Shift-click the header toggle to reset an explicit
theme to the system preference.

The generated site serves the supplied Vault Alarm, Atkinson Hyperlegible
and Berkeley Mono WOFF2 files directly from /assets/. The build reads
`~/Downloads/Everyware-Starter.zip` by default. Set `EVERYWARE_KIT` to
another archive path or `EVERYWARE_FONTS` to an external folder containing
the same files. Missing fonts fail the build. Keep originals outside Git.
Do not serve the project directory, previews, calculator, proofs or archive.
The owner confirmed embedding coverage for everyware.getmoist.dev.

## GitHub Pages

The public repository is ducks/everyware. Its Pages workflow builds
`site/` on main when the site or workflow changes, or on manual dispatch.
Only the checked `result-site/public/` directory goes to Pages. The custom
domain lives in Pages settings. Name.com routes the everyware CNAME to
`ducks.github.io`. Preserve this order when setting up a new domain.

Repository Actions secrets VAULT_ALARM_WOFF2, ATKINSON_HYPERLEGIBLE_WOFF2
and BERKELEY_MONO_WOFF2 contain the base64-encoded webfonts. These keep
binaries out of Git history. Browsers can download them from the site.
To update one, verify the local build and pipe the corresponding file
into `gh secret set`, then dispatch the workflow again.

```sh
base64 -w0 result-site/public/assets/vault-alarm-regular.woff2 | gh secret set VAULT_ALARM_WOFF2 -R ducks/everyware
```

Keep this site informational. Revisit [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)
before adding sales or a commercial application.

## Browser checks

Use Node 22+ with Playwright and headless Firefox. Test dependencies and
screenshots stay under the ignored result-site directory.

```sh
npm install --prefix result-site --no-audit --no-fund playwright@1.65.1
result-site/node_modules/.bin/playwright install firefox
make site-browser
```

The suite launches a temporary loopback server. It checks the theme,
keyboard navigation, font loading, layout, pricing, disabled storage and
scripts, and missing URLs. See `result-site/screens/` for full-page home
and pricing renders in both themes at seven widths. The zoom check models
a 1536 × 1024 display at 200% using a 768 × 512 CSS viewport at 2× density.

## Editing

Edit page fragments in `site/content/` and the shared shell in
`site/layout.html`. Keep the rate, unit, terms and enrollment message in
`content/offer.json`. Use `$status` in fragments for the shared notice.
Use two dollar signs for a literal dollar in a template.

Field notes and Research are parked in `site/drafts/`. To restore them,
move their fragments back to `content/`, restore their routes and links
and update the retired route checks in `check.py`.

For a new field note, add an entry to `PAGES` in `build.py` with a path
such as `/field-notes/first-read/`, a label, unique heading and description.
Write `content/field-notes/first-read.html` starting below the H1. Link to
it from `content/field-notes.html` and include a link back. Use ordinary
root-relative directory URLs. Run both test targets. Keep plans distinct
from completed observations.

## Before taking orders

- Validate sustained CPU, memory, disk, transfer and operator time against
  the proposed rate. Set caps and support hours from measured costs.
- Verify recovery, export, cancellation and deletion on a dedicated test
  machine. Define backup responsibility, retention and abuse handling.
- Review customer access and provider terms. Document the trust boundary
  and confirm the publication experiment before making any retention claim.

## CLI screenshots

From the repository root, after setting up the browser checks, run
`TMPDIR="$PWD/result-site" node site/capture.cjs` to refresh the two PNGs
in `site/assets/`. The script uses the checked-out CLI and a disposable
profile. It runs only local commands. Check the results before committing,
especially after a version change. The homepage screenshots for the README
come from the day and night browser checks at 1280 pixels.
