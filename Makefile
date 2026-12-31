SHELL := /bin/bash
NIX := nix --extra-experimental-features 'nix-command flakes'
FLAGS ?= --offline
.DEFAULT_GOAL := help
.PHONY: help check policy lab unit build
help:
	@echo 'connect, install-connect, package-connect, check (offline), unit, policy, lab, fixtures, vm, build (configured VPS only). See docs/operations.md and make do-help.'
	@echo "site, site-preview, site-test, site-browser. See site/README.md."
	@echo "pilot-test, pilot-smoke (synthetic loopback), pilot-lint. See scripts/pilot --help and docs/pilot.md."
unit:
	bash -n scripts/peer
	bash -n scripts/host
	bash -n scripts/management
	bash -n scripts/vault
	bash -n tests/tunnel.sh
	bash -n tests/placeville.sh
	python3 -m unittest discover -s tests
policy:
	@$(NIX) eval $(FLAGS) --impure --json --file tests/policy.nix
lab:
	@set -euo pipefail; \
	f=$$($(NIX) build $(FLAGS) --no-link --print-out-paths .#freenet); \
	d=$$($(NIX) build $(FLAGS) --no-link --print-out-paths .#fdev); \
	$(NIX) eval $(FLAGS) --impure --json --file tests/policy.nix | \
	unshare -Urn env -i PATH="$$f/bin:$$d/bin:$$PATH" python3 tests/lab.py
check: unit lab
build:
	scripts/host build
.PHONY: vm
vm:
	$(NIX) build --no-link -L --impure --file tests/vm.nix
.PHONY: fixtures
fixtures:
	@set -euo pipefail; \
	paths=$$($(MAKE) --no-print-directory policy); \
	$(NIX) build --no-link --print-out-paths "$$(jq -r .bootstrap <<<"$$paths")^out" "$$(jq -r .system <<<"$$paths")^out"

include Makefile.do

.PHONY: connect install-connect package-connect
PREFIX ?= $(HOME)/.local
connect:
	@./scripts/everyware connect
install-connect:
	@set -eu; tmp=$$(mktemp); trap 'rm -f -- "$$tmp"' EXIT; \
	python3 scripts/package.py "$$tmp"; \
	install -Dm755 "$$tmp" "$(DESTDIR)$(PREFIX)/bin/everyware"
package-connect:
	@set -euo pipefail; \
	version=$$(./scripts/everyware --version); \
	dir="result-connect/$${version#everyware }"; \
	python3 scripts/package.py "$$dir/everyware"; \
	install -m644 LICENSE "$$dir/LICENSE"; \
	(cd "$$dir" && sha256sum everyware LICENSE > SHA256SUMS && sha256sum -c SHA256SUMS); \
	echo "Standalone Connect client in $$dir/"

.PHONY: site site-preview site-test site-browser
site:
	python3 site/build.py
site-preview: site
	python3 site/serve.py
site-test: site
	python3 site/check.py
site-browser: site-test
	TMPDIR="$(CURDIR)/result-site" node site/browser.cjs

.PHONY: pilot-smoke pilot-test pilot-lint
pilot-smoke:
	python3 tests/pilot_smoke.py --two-samples
pilot-test:
	python3 -m unittest discover -s tests -p 'test_pilot.py'
pilot-lint:
	ruff format --isolated --target-version py310 --check scripts/pilot scripts/pilot_*.py tests/*pilot*.py
	ruff check --isolated --target-version py310 --select E4,E7,E9,F,I scripts/pilot scripts/pilot_*.py tests/*pilot*.py
	shellcheck -s bash tests/placeville.sh tests/tunnel.sh
