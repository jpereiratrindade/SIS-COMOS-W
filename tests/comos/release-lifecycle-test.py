#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
import importlib.machinery
import importlib.util
import pathlib
import signal
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
P = ROOT / 'board/comos-w-seat/rootfs/usr/sbin/comos-seat-cleanup'
loader = importlib.machinery.SourceFileLoader('cleanup', str(P))
spec = importlib.util.spec_from_loader(loader.name, loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)


class LifecycleTest(unittest.TestCase):
    def test_empty_seat(self):
        with patch.object(mod, 'seat_processes', return_value=iter(())), patch.object(mod.signal, 'pidfd_send_signal') as send:
            self.assertTrue(mod.drain())
            send.assert_not_called()

    def test_term_then_empty(self):
        with patch.object(mod, 'seat_processes', side_effect=[iter([9]), iter([])]), patch.object(mod.signal, 'pidfd_send_signal') as send, patch.object(mod.time, 'sleep'):
            self.assertTrue(mod.drain())
            send.assert_called_once_with(9, signal.SIGTERM)

    def test_escalation(self):
        with patch.object(mod, 'seat_processes', side_effect=[iter([9]), iter([9]), iter([])]), patch.object(mod.signal, 'pidfd_send_signal') as send, patch.object(mod.time, 'sleep'):
            self.assertTrue(mod.drain(grace=0, hard=1))
            self.assertEqual([x.args[1] for x in send.call_args_list], [signal.SIGTERM, signal.SIGKILL])

    def test_refuse_if_still_alive(self):
        with patch.object(mod, 'seat_processes', side_effect=lambda: iter([9])), patch.object(mod.signal, 'pidfd_send_signal'), patch.object(mod.time, 'sleep'):
            self.assertFalse(mod.drain(grace=0, hard=0))


if __name__ == '__main__':
    unittest.main()
