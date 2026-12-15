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
