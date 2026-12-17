#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader('sis_windows', str(HERE/'sis-windows'))
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)

TREE = {'type':'root','nodes':[{'type':'workspace','name':'1','id':7,'nodes':[
    {'type':'con','id':9,'nodes':[{'type':'con','id':10,'app_id':'firefox','name':'ChatGPT','focused':True}]},
    {'type':'con','id':11,'window':42,'name':'X client'}], 'floating_nodes':[
    {'type':'floating_con','id':12,'nodes':[{'type':'con','id':13,'app_id':'org.sis.comos.graph','name':'SIS Graph'}]}]}]}

class Tests(unittest.TestCase):
    def test_window_tree(self):
        ws=m.windows(TREE)
        self.assertEqual([w['id'] for w in ws], [10,11,13]); self.assertTrue(ws[0]['focused'])
        self.assertEqual(ws[-1]['workspace'],'1')
    def test_window_actions(self):
        with patch.object(m,'sway',side_effect=[TREE,[{'success':True}]]) as fn:
            m.action(10,'focus'); self.assertEqual(fn.call_args.args, ('command','[con_id=10] focus'))
        with patch.object(m,'sway',return_value=TREE):
            with self.assertRaises(RuntimeError): m.action(999,'kill')
        with self.assertRaises(ValueError): m.action(10,'exec shell')
        with self.assertRaises(ValueError): m.action('10] exec x','focus')
    def test_rejected_action(self):
        with patch.object(m,'sway',side_effect=[TREE,[{'success':False}]]):
            with self.assertRaises(RuntimeError): m.action(10,'focus')
    def test_bar(self):
        bs=m.blocks(m.windows(TREE)); self.assertEqual(bs[0]['name'],'apps')
        self.assertEqual(bs[1]['instance'],'10'); self.assertIn('(3)',bs[-1]['full_text'])
    def test_click(self):
        e={'name':'window','instance':'10','button':1}
        self.assertEqual(m.click_command(e,{'10'}), ['focus','10'])
        self.assertIsNone(m.click_command(e,{'99'}))
        e['button']=3; self.assertEqual(m.click_command(e,{'10'}), ['window-menu','10'])
    def test_menu_cannot_inject_command(self):
        with patch.object(m.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'arbitrary command\n')):
            self.assertIsNone(m.select_item([('Chat','org.sis.Chat.desktop')],'apps'))
    def test_gio_catalog_and_launch(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); user=d/'user'; system=d/'system'; marker=d/'marker'
            for root in (user,system): (root/'applications').mkdir(parents=True)
            def entry(root, name, extra='', exe='/bin/sh'):
                (root/'applications'/name).write_text('[Desktop Entry]\nType=Application\nName='+name+'\nExec='+exe+'\n'+extra)
            entry(system,'visible.desktop'); entry(system,'hidden.desktop','Hidden=true\n')
            entry(system,'nodisplay.desktop','NoDisplay=true\n'); entry(system,'wrong.desktop','OnlyShowIn=GNOME;\n')
            entry(system,'missing.desktop','TryExec=/nonexistent-sis-executable\n')
            entry(system,'shadow.desktop'); entry(user,'shadow.desktop','Hidden=true\n')
            # Run a real user-level process (no shell evaluation by our launcher).
            runner=d/'runner'; runner.write_text('#!/bin/sh\nprintf ok > "'+str(marker)+'"\n'); runner.chmod(0o755)
            entry(user,'launch.desktop',exe=str(runner))
            env={**os.environ,'XDG_DATA_HOME':str(user),'XDG_DATA_DIRS':str(system),'XDG_CURRENT_DESKTOP':'SIS:sway'}
            def go(code):
                return subprocess.run([sys.executable,'-c',code,str(HERE/'sis-windows')],env=env,check=True,capture_output=True,text=True)
            pre='import runpy,sys,json; m=runpy.run_path(sys.argv[1]); c=m["Catalog"](); '
            result=go(pre+'print(json.dumps(c.apps()))'); ids={a['id'] for a in json.loads(result.stdout)}
            self.assertEqual(ids,{'visible.desktop','launch.desktop'})
            go(pre+'c.launch("launch.desktop")')
            for _ in range(50):
                if marker.exists(): break
                time.sleep(.02)
            self.assertEqual(marker.read_text(),'ok')
            fail=subprocess.run([sys.executable,'-c',pre+'c.launch("hidden.desktop")',str(HERE/'sis-windows')],env=env,capture_output=True)
            self.assertNotEqual(fail.returncode,0)

if __name__=='__main__': unittest.main(verbosity=2)
