.PHONY: test cli gui smoke-gui demo
PYTHON ?= python3

test:
	$(PYTHON) -B tests/comos/workstation-test.py

cli:
	$(PYTHON) -B workstation/comos_w.py --cli

gui:
	$(PYTHON) -B workstation/comos_w.py

smoke-gui:
	xvfb-run -a $(PYTHON) -B workstation/comos_w.py --smoke-gui

demo:
	$(PYTHON) -B workstation/comos_w.py --snapshot examples/node-synthetic.json
