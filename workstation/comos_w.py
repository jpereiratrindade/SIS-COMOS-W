#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""COMOS-W EXP00-W: local autonomy and explicit, observational namespaces."""
import argparse
import json
import os
import platform
import re
import stat
import sys
import time
from pathlib import Path

SCHEMA = 'comos.node.snapshot.v1'
LIMIT = 16384
FIELDS = {'schema','node_id','hostname','kernel','arch','boot_id','captured_unix','cpu_online','ram_pages','page_bytes'}

def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result: raise ValueError('duplicate field')
        result[k] = v
    return result

def validate(raw):
    if len(raw) > LIMIT: raise ValueError('snapshot exceeds limit')
    obj = json.loads(raw.decode('utf-8'), object_pairs_hook=unique)
    if not isinstance(obj, dict) or set(obj) != FIELDS or obj['schema'] != SCHEMA:
        raise ValueError('unsupported snapshot schema')
    if not isinstance(obj['node_id'], str) or not re.fullmatch(r'[0-9a-f]{32}', obj['node_id']):
        raise ValueError('invalid node ID')
    if not isinstance(obj['boot_id'], str) or not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', obj['boot_id']):
        raise ValueError('invalid boot ID')
    for k in ('hostname','kernel','arch'):
        if not isinstance(obj[k], str) or not re.fullmatch(r'[ -~]{1,128}', obj[k]):
            raise ValueError('invalid text: '+k)
    for k, lo, hi in [('captured_unix',1,2**63-1),('cpu_online',1,2**20),('ram_pages',1,2**48),('page_bytes',1,2**24)]:
        if type(obj[k]) is not int or not lo <= obj[k] <= hi: raise ValueError('invalid number: '+k)
    return obj

def read_snapshot(path):
    fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode): raise ValueError('regular file required')
        with os.fdopen(fd,'rb',closefd=False) as f: raw=f.read(LIMIT+1)
        return validate(raw)
    finally: os.close(fd)

def local():
    return {'source':'local observation','hostname':platform.node(),'kernel':platform.release(),
            'arch':platform.machine(),'cpu_online':os.cpu_count(),
            'ram_pages':os.sysconf('SC_PHYS_PAGES'),'page_bytes':os.sysconf('SC_PAGE_SIZE'),
            'observed_unix':int(time.time())}

class Workspace:
    def __init__(self): self.nodes={}
    def add(self, path):
        obj=read_snapshot(path); key=obj['node_id']
        if key in self.nodes: raise ValueError('ID already present; remove explicitly before importing another observation')
        self.nodes[key]=obj
        return key
    def names(self): return ['local']+sorted(self.nodes)
    def describe(self, key):
        if key=='local': return local()
        if key not in self.nodes: raise ValueError('unknown resource')
        return {'source':'imported offline snapshot','trust':'unverified','availability':'unknown','observation':self.nodes[key]}
    def command(self, text):
        # No shell, eval, subprocess, network or implicit execution from text panes.
        if len(text)>128: raise ValueError('command too long')
        parts=text.split()
        if parts==['help']: return 'help | list | local | show NODE_ID | forget NODE_ID'
        if parts==['list']: return '\n'.join(self.names())
        if parts==['local']: return json.dumps(self.describe('local'),indent=2,ensure_ascii=True)
        if len(parts)==2 and parts[0]=='show': return json.dumps(self.describe(parts[1]),indent=2,ensure_ascii=True)
        if len(parts)==2 and parts[0]=='forget' and parts[1] in self.nodes:
            del self.nodes[parts[1]]; return 'Observation removed from session.'
        raise ValueError('unsupported command; type help')

def gui(workspace, smoke=False, state_dir=None):
    from text_gui import run
    run(workspace, smoke, state_dir)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--snapshot',action='append',default=[]);parser.add_argument('--cli',action='store_true');parser.add_argument('--smoke-gui',action='store_true');parser.add_argument('--inspect',metavar='PATH');parser.add_argument('--state-dir',type=Path);args=parser.parse_args()
    w=Workspace()
    try:
        for p in args.snapshot:w.add(p)
        if args.inspect is not None:
            from text_workspace import inspect
            print(json.dumps(inspect(w,args.inspect),indent=2,ensure_ascii=True))
        elif args.cli:
            print(w.command('list'))
            for key in w.names():print(json.dumps(w.describe(key),ensure_ascii=True))
        else:
            try:
                import tkinter
            except ImportError:
                print('comos-w: Tk unavailable; use --cli or install Python Tk',file=sys.stderr);return 1
            try: gui(w,args.smoke_gui,args.state_dir)
            except tkinter.TclError as exc:
                print('comos-w: GUI unavailable: '+str(exc),file=sys.stderr);return 1
    except KeyboardInterrupt: return 130
    except (ValueError,OSError,RecursionError) as e:print('comos-w: '+str(e),file=sys.stderr);return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
