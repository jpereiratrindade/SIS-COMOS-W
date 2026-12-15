#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
import io,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'workstation'))
from native_bridge import Bridge,serve,LIMIT

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.directory=Path(self.tmp.name)/'state';self.bridge=Bridge(self.directory)
    def test_list(self):
        self.assertIn('/local/cpu',[x['path'] for x in self.bridge.call({'op':'list'})])
    def test_inspect(self):
        self.assertGreater(self.bridge.call({'op':'inspect','path':'/local/memory'})['physical_bytes'],0)
    def test_refuse(self):
        for request in ({'op':'exec','command':'id'},{'op':'inspect','path':'/local/cpu; id'},{'op':'inspect','path':None},{'op':'list','extra':1},['list']):
            with self.subTest(request=request),self.assertRaises(ValueError):self.bridge.call(request)
    def test_import(self):
        p=self.bridge.call({'op':'import','file':str(ROOT/'examples/node-synthetic.json')})
        result=self.bridge.call({'op':'inspect','path':p})
        self.assertEqual(result['trust'],'unverified');self.assertEqual(result['availability'],'unknown')
    def test_save(self):
        notes={'research':'/local/memory','hypotheses':'não executável'}
        with self.assertRaises(ValueError):self.bridge.call({'op':'save','notes':notes})
        self.bridge.call({'op':'load'});self.bridge.call({'op':'save','notes':notes})
        self.assertEqual(Bridge(self.directory).call({'op':'load'}),notes)
    def test_protocol(self):
        source=io.BytesIO(b'{"op":"list"}\n{"op":"list","op":"save"}\n{"op":"inspect","path":"/local/cpu"}\n')
        sink=io.BytesIO();self.assertEqual(serve(self.bridge,source,sink),0)
        self.assertEqual([json.loads(x)['ok'] for x in sink.getvalue().splitlines()],[True,False,True])
    def test_framing(self):
        for payload in (b' '* (LIMIT+1)+b'\n',b'{"op":"list"}'):
            sink=io.BytesIO();self.assertEqual(serve(self.bridge,io.BytesIO(payload),sink),2);self.assertEqual(sink.getvalue(),b'')
if __name__=='__main__':unittest.main()
