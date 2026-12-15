#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Workstation adapter; shared Foundation owns planning, state and execution."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'dependencies/SIS-COMOS/foundation/python'))
from parts_build import cli
if __name__ == '__main__':
    sys.argv[1:1] = ['--workspace', str(ROOT), '--spec', str(ROOT/'contracts/workstation-parts.json')]
    cli()
