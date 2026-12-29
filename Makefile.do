# Included by the root Makefile. Also works as make -f Makefile.do.
DO_SIZE := s-2vcpu-4gb
export DO_NAME DO_REGION DO_SIZE

.PHONY: do-help do-plan do-test do-discover do-catalog do-preflight do-prepare do-create do-status do-roam do-lock do-open-peer do-close-peer do-destroy
do-help:
	@echo 'Offline: do-plan (set DO_NAME and DO_REGION), do-test, do-integration'
	@echo 'Local image build and boot test: do-image do-image-check'
	@echo 'Read-only account access: do-discover do-catalog do-preflight do-status'
	@echo 'Live changes: do-prepare do-create do-roam do-lock do-open-peer do-close-peer do-destroy'
	@echo 'Read docs/digitalocean.md before using an account.'
do-test:
	@python3 -m unittest discover -s tests -p 'test_do.py'
do-plan do-discover do-catalog do-preflight do-prepare do-create do-status do-roam do-lock do-open-peer do-close-peer do-destroy:
	@python3 scripts/digitalocean.py $(@:do-%=%)

.PHONY: do-integration
do-integration:
	@unshare -Urn python3 tests/do_api.py

.PHONY: do-image do-image-check
do-image:
	nix --extra-experimental-features 'nix-command flakes' build --impure --file images/digitalocean.nix --out-link result-do
	cd result-do && sha256sum -c SHA256SUMS
do-image-check: do-image
	qemu-img check -f qcow2 result-do/everyware-do-x86_64.qcow2
	unshare -Urn python3 tests/do_image.py result-do/everyware-do-x86_64.qcow2
