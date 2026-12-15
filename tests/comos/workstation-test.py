#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
import importlib.util,json,pathlib,tempfile,unittest,os
ROOT=pathlib.Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('comos_w',ROOT/'workstation/comos_w.py');w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
def sample():return dict(schema=w.SCHEMA,node_id='a'*32,hostname='comos-169',kernel='6.18.7',arch='x86_64',boot_id='12345678-1234-1234-1234-123456789abc',captured_unix=1790000000,cpu_online=4,ram_pages=4000000,page_bytes=4096)
class Tests(unittest.TestCase):
    def test_local(self): self.assertEqual(w.Workspace().names(),['local']);self.assertGreater(w.local()['cpu_online'],0)
    def test_good(self):self.assertEqual(w.validate(json.dumps(sample()).encode()),sample())
    def test_invalid(self):
        for k,v in [('cpu_online',True),('cpu_online',0),('node_id','../bad'),('hostname','\x1b[31m'),('boot_id','bad'),('schema','other'),('ram_pages',2**60)]:
            with self.subTest(k=k,v=v):
                obj=sample();obj[k]=v
                with self.assertRaises(ValueError):w.validate(json.dumps(obj).encode())
    def test_extra(self):
        obj=sample();obj['execute']='rm -rf /'
        with self.assertRaises(ValueError):w.validate(json.dumps(obj).encode())
    def test_duplicate(self):
        with self.assertRaises(ValueError):w.validate(b'{"schema":1,"schema":2}')
    def test_size(self):
        with self.assertRaises(ValueError):w.validate(b' '*16385)
    def test_command(self):
        s=w.Workspace()
        for cmd in ['local; id','exec id','show ../foo','forget local','local | sh']:
            with self.assertRaises(ValueError):s.command(cmd)
    def test_import(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'node.json';p.write_text(json.dumps(sample()));s=w.Workspace();key=s.add(p)
            self.assertEqual(s.describe(key)['availability'],'unknown');self.assertEqual(s.describe(key)['trust'],'unverified')
            with self.assertRaises(ValueError):s.add(p)
            s.command('forget '+key);self.assertEqual(s.names(),['local'])
    def test_synthetic_fixture(self):
        s=w.Workspace();key=s.add(ROOT/'examples/node-synthetic.json');record=s.describe(key)
        self.assertEqual(record['observation']['hostname'],'synthetic-node')
        self.assertEqual(record['availability'],'unknown');self.assertEqual(record['trust'],'unverified')
    def test_special_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'link';p.symlink_to('/dev/null')
            with self.assertRaises(OSError):w.read_snapshot(p)
            p.unlink();os.mkfifo(p)
            with self.assertRaises(ValueError):w.read_snapshot(p)
if __name__=='__main__':unittest.main()
