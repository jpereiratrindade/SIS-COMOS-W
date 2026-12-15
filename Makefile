.PHONY: test cli gui smoke-gui demo rust test-rust
PYTHON ?= python3
RUSTC ?= rustc

test:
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

rust:
	mkdir -p build
	$(RUSTC) --edition=2021 -D warnings -O tools/comos-observe.rs -o build/comos-observe

test-rust: rust
	$(RUSTC) --edition=2021 -D warnings --test tools/comos-observe.rs -o build/comos-observe-tests
	./build/comos-observe-tests
	./build/comos-observe

.PHONY: native-test native-config native-source native-build native-data native-run
native-test: test
	$(PYTHON) -B tests/comos/native-bridge-test.py
	$(PYTHON) -B tests/comos/native-profile-test.py
native-config:
	./scripts/native-w-build.sh config
native-source:
	./scripts/native-w-build.sh source
native-build:
	./scripts/native-w-build.sh build
native-data:
	./scripts/native-w-data.sh
native-run:
	./scripts/native-w-qemu.sh
