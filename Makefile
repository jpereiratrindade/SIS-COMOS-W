.PHONY: test cli gui smoke-gui demo rust test-rust
PYTHON ?= python3
RUSTC ?= rustc

test: foundation-check
	$(PYTHON) -B tests/comos/workstation-test.py
	$(PYTHON) -B tests/comos/text-workspace-test.py

cli:
	$(PYTHON) -B workstation/comos_w.py --cli

gui:
	$(PYTHON) -B workstation/comos_w.py

smoke-gui:
	xvfb-run -a $(PYTHON) -B workstation/comos_w.py --smoke-gui

demo:
	$(PYTHON) -B workstation/comos_w.py --snapshot examples/node-synthetic.json

rust: foundation-check
	mkdir -p build
	$(RUSTC) --edition=2021 -D warnings -O tools/comos-observe.rs -o build/comos-observe
	$(RUSTC) --edition=2021 -D warnings -O tools/comos-contract-check.rs -o build/comos-contract-check
	$(RUSTC) --edition=2021 -D warnings -O tools/comos-dev-policy.rs -o build/comos-dev-policy
	$(RUSTC) --edition=2021 -D warnings -O tools/comos-pkg-verify.rs -o build/comos-pkg-verify

test-rust: rust
	$(RUSTC) --edition=2021 -D warnings --test tools/comos-observe.rs -o build/comos-observe-tests
	./build/comos-observe-tests
	./build/comos-observe
	$(RUSTC) --edition=2021 -D warnings --test tools/comos-contract-check.rs -o build/comos-contract-check-tests
	./build/comos-contract-check-tests
	./build/comos-contract-check node-snapshot examples/node-synthetic.json
	$(RUSTC) --edition=2021 -D warnings --test tools/comos-dev-policy.rs -o build/comos-dev-policy-tests
	./build/comos-dev-policy-tests
	$(RUSTC) --edition=2021 -D warnings --test tools/comos-pkg-verify.rs -o build/comos-pkg-verify-tests
	./build/comos-pkg-verify-tests

.PHONY: native-test foundation-test host-ui host-ui-test native-config native-source native-build native-data native-run live-config live-source live-build live-run vm-verify
foundation-test: foundation-check
	$(PYTHON) -B tests/comos/foundation-storage-test.py
	$(PYTHON) -B tests/comos/native-profile-test.py --profile live
native-test: test foundation-test
	$(PYTHON) -B tests/comos/native-bridge-test.py
	$(PYTHON) -B tests/comos/dev-workspace-test.py
	$(PYTHON) -B tests/comos/pkg-manager-test.py
	$(PYTHON) -B tests/comos/native-profile-test.py --profile qemu
host-ui: foundation-check
	cmake -S native -B build/native-ui
	cmake --build build/native-ui -j1
host-ui-test: host-ui
	$(PYTHON) -B tests/comos/native-ui-smoke-test.py
native-config:
	./scripts/native-w-build.sh --profile qemu config
native-source:
	./scripts/native-w-build.sh --profile qemu source
native-build:
	./scripts/native-w-build.sh --profile qemu build
native-data:
	./scripts/native-w-data.sh
native-run:
	./scripts/native-w-qemu.sh
live-config:
	./scripts/native-w-build.sh --profile live config
live-source:
	./scripts/native-w-build.sh --profile live source
live-build:
	./scripts/native-w-build.sh --profile live build
live-run:
	./scripts/live-w-qemu.sh
vm-verify:
	$(PYTHON) -B tests/comos/vm-foundation-verify.py

.PHONY: foundation-check
foundation-check:
	@./scripts/check-foundation.sh
