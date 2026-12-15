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
	$(PYTHON) -B tests/comos/native-profile-test.py
native-test: test foundation-test
	$(PYTHON) -B tests/comos/native-bridge-test.py
	$(PYTHON) -B tests/comos/dev-workspace-test.py
	$(PYTHON) -B tests/comos/pkg-manager-test.py
	$(PYTHON) -B tests/comos/graph-live-policy-test.py
	$(PYTHON) -B tests/comos/live-boot-test.py
	$(PYTHON) -B tests/comos/pkg-operational-test.py
	$(PYTHON) -B tests/comos/graph-integration-test.py
# SIS-GRAPH is the sole native workstation profile.
.PHONY: graph-config graph-source graph-build graph-rebuild graph-run graph-inspect graph-plan graph-session graph-kernel graph-boot graph-assembly graph-migrate-plan graph-migrate graph-reconcile
graph-config:
	./scripts/graph-live-build.sh config
graph-source:
	./scripts/graph-live-build.sh source
graph-build:
	./scripts/graph-live-build.sh build
graph-rebuild:
	./scripts/graph-live-build.sh rebuild-graph
graph-inspect:
	./scripts/graph-live-build.sh inspect
graph-plan:
	./scripts/graph-live-build.sh plan
graph-session:
	./scripts/graph-live-build.sh session
graph-kernel:
	./scripts/graph-live-build.sh kernel
graph-boot:
	./scripts/graph-live-build.sh boot
graph-assembly:
	./scripts/graph-live-build.sh assembly
graph-migrate-plan:
	./scripts/graph-live-build.sh migrate-plan
graph-migrate:
	./scripts/graph-live-build.sh migrate
graph-reconcile:
	./scripts/graph-live-build.sh reconcile
graph-run:
	./scripts/live-w-qemu.sh
# Old entry points are compatibility aliases, never Qt.
native-config live-config: graph-config
native-source live-source: graph-source
native-build live-build: graph-build
native-run live-run: graph-run
host-ui: foundation-check
	cmake -S graph -B build/graph -DSIS_GRAPH_X11=OFF -DSIS_GRAPH_WAYLAND=OFF
	cmake --build build/graph -j1
host-ui-test: host-ui
	ctest --test-dir build/graph --output-on-failure
native-data vm-verify:
	@echo 'Retired direct-kernel Qt VM workflow. Use graph-run; runtime acceptance must be ported.' >&2; exit 2

.PHONY: foundation-check
foundation-check:
	@./scripts/check-foundation.sh
