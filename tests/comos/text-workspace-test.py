#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'workstation'))
from comos_w import Workspace
from text_workspace import NoteStore, paths, inspect, encode, decode

class Tests(unittest.TestCase):
    def test_local(self):
        w=Workspace();self.assertIn('/local/cpu',paths(w));self.assertGreater(inspect(w,'/local/cpu')['cpu_online'],0)
        self.assertGreater(inspect(w,'/local/memory')['physical_bytes'],0)
        self.assertGreater(inspect(w,'/local/storage')['total_bytes'],0)
        self.assertGreater(inspect(w,'/local/processes')['visible_pids'],0)
    def test_nodes(self):
        w=Workspace();key=w.add(ROOT/'examples/node-synthetic.json');p='/nodes/'+key
        self.assertIn(p,paths(w));self.assertEqual(inspect(w,p)['trust'],'unverified')
        self.assertEqual(inspect(w,p)['availability'],'unknown');self.assertEqual(inspect(w,'/nodes')['nodes'][0]['hostname'],'synthetic-node')
    def test_selection_reject(self):
        for p in ['local','/etc/passwd','/local/../etc','/local/cpu; id','/local/cpu | sh','/nodes/unknown','/local/cpu\n/local/memory']:
            with self.subTest(p=p),self.assertRaises(ValueError):inspect(Workspace(),p)
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state';s=NoteStore(path);self.assertEqual(s.load(),{'research':'','hypotheses':''});self.assertFalse(path.exists())
            notes={'research':'Ciência\n/local/cpu','hypotheses':'test'};s.save(notes)
            self.assertEqual(NoteStore(path).load(),notes);self.assertEqual((path/'notes.json').stat().st_mode&0o777,0o600)
            s.save({'research':'updated','hypotheses':''});self.assertEqual(NoteStore(path).load()['research'],'updated')
    def test_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=NoteStore(d),NoteStore(d);a.load();b.load();a.save({'research':'A','hypotheses':''})
            with self.assertRaises(ValueError):b.save({'research':'B','hypotheses':''})
            self.assertEqual(NoteStore(d).load()['research'],'A')
    def test_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'notes.json';p.write_bytes(b'{bad');p.chmod(0o600);s=NoteStore(d)
            with self.assertRaises(ValueError):s.load()
            with self.assertRaises(ValueError):s.save({'research':'','hypotheses':''})
            self.assertEqual(p.read_bytes(),b'{bad')
    def test_symlinks(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'notes.json';p.symlink_to('/dev/null')
            with self.assertRaises(OSError):NoteStore(d).load()
            p.unlink();p.symlink_to(d)
            with self.assertRaises(OSError):NoteStore(p).load()
    def test_fifo(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkfifo(Path(d)/'notes.json',0o600)
            with self.assertRaises(ValueError):NoteStore(d).load()
    def test_limits(self):
        for notes in [{'research':'a'*65537,'hypotheses':''},{'research':None,'hypotheses':''},{'research':'','hypotheses':'','extra':''}]:
            with self.assertRaises(ValueError):encode(notes)
        with self.assertRaises(ValueError):decode(b' '*1048577)
        with self.assertRaises(ValueError):decode(b'{"schema":"x","schema":"y","notes":{}}')
    def test_private_directory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state';p.mkdir(mode=0o755)
            with self.assertRaises(ValueError):NoteStore(p).load()
if __name__=='__main__':unittest.main()
