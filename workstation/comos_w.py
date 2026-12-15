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

def gui(workspace, smoke=False):
    import tkinter as tk
    from tkinter import ttk, filedialog, font
    root=tk.Tk(); root.title('COMOS-W | Text workspace | EXP00-W2')
    width=min(1060,max(640,root.winfo_screenwidth()-80))
    height=min(650,max(420,root.winfo_screenheight()-110))
    root.geometry(f'{width}x{height}');root.minsize(600,380)
    fixed=font.Font(root=root,font='TkFixedFont');fixed.configure(size=10)
    def zoom(delta):
        fixed.configure(size=max(8,min(24,int(fixed.cget('size'))+delta)))
        return 'break'
    root.columnconfigure(0,weight=1);root.rowconfigure(1,weight=1)
    bar=ttk.Frame(root,padding=8);bar.grid(row=0,column=0,sticky='ew')
    ttk.Label(bar,text='COMOS-W  /  Local first',font=('TkDefaultFont',14,'bold')).pack(side='left')
    ttk.Label(bar,text='Offline observations • no remote execution').pack(side='right')
    panes=ttk.Panedwindow(root,orient='horizontal');panes.grid(row=1,column=0,sticky='nsew')
    left=ttk.Frame(panes,padding=8);right=ttk.Frame(panes,padding=8);panes.add(left,weight=1);panes.add(right,weight=3)
    ttk.Label(left,text='Resource namespace').pack(anchor='w')
    resource_frame=ttk.Frame(left);resource_frame.pack(fill='both',expand=True)
    resources=tk.Listbox(resource_frame,width=24,font=fixed,exportselection=False)
    rscroll=ttk.Scrollbar(resource_frame,orient='vertical',command=resources.yview)
    resources.configure(yscrollcommand=rscroll.set);rscroll.pack(side='right',fill='y');resources.pack(side='left',fill='both',expand=True)
    ttk.Label(right,text='Observation / output (read only)').pack(anchor='w')
    def text_pane(height,**kwargs):
        frame=ttk.Frame(right);frame.pack(fill='both',expand=True)
        widget=tk.Text(frame,height=height,wrap='word',font=fixed,**kwargs)
        scroll=ttk.Scrollbar(frame,orient='vertical',command=widget.yview)
        widget.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');widget.pack(side='left',fill='both',expand=True)
        return widget
    out=text_pane(8,state='disabled')
    ttk.Label(right,text='Research notes (editable, not executable; session only)').pack(anchor='w',pady=(8,0))
    notes=text_pane(5,undo=True)
    notes.insert('1.0','Hypotheses / evidence / questions\n\n')
    status=tk.StringVar(value='Ready locally. Imported observations are not authenticated.')
    line=ttk.Frame(root,padding=8);line.grid(row=2,column=0,sticky='ew');line.columnconfigure(1,weight=1)
    ttk.Label(line,text='Command:').grid(row=0,column=0)
    entry=ttk.Entry(line);entry.grid(row=0,column=1,sticky='ew',padx=8)
    def output(s):
        out.configure(state='normal');out.delete('1.0','end');out.insert('1.0',s);out.configure(state='disabled')
    def refresh():
        resources.delete(0,'end')
        for key in workspace.names():resources.insert('end',key)
    def select(_=None):
        idx=resources.curselection()
        if idx: output(json.dumps(workspace.describe(resources.get(idx[0])),indent=2,ensure_ascii=True))
    def execute(_=None):
        try: output(workspace.command(entry.get()));status.set('Local command completed.');refresh()
        except (ValueError,OSError) as exc: status.set(str(exc))
    def load():
        path=filedialog.askopenfilename(title='Import offline snapshot',filetypes=[('JSON','*.json'),('All files','*')])
        if path:
            try:
                key=workspace.add(path);refresh();output(json.dumps(workspace.describe(key),indent=2,ensure_ascii=True));status.set('Imported, unverified; availability unknown.')
            except (ValueError,OSError,RecursionError) as exc: status.set('Refused: '+str(exc))
    ttk.Button(left,text='Import snapshot…',command=load).pack(fill='x',pady=5)
    ttk.Button(line,text='Run explicit command',command=execute).grid(row=0,column=2)
    ttk.Label(line,textvariable=status,wraplength=width-36).grid(row=1,column=0,columnspan=3,sticky='w',pady=(5,0))
    resources.bind('<<ListboxSelect>>',select);entry.bind('<Return>',execute)
    ttk.Button(left,text='Text +',command=lambda:zoom(1)).pack(fill='x')
    ttk.Button(left,text='Text −',command=lambda:zoom(-1)).pack(fill='x')
    root.bind('<Control-plus>',lambda _:zoom(1));root.bind('<Control-equal>',lambda _:zoom(1));root.bind('<Control-minus>',lambda _:zoom(-1))
    refresh();output(workspace.command('local'));entry.focus_set()
    if smoke:
        root.update_idletasks();entry.insert(0,'list');execute();assert out.get('1.0','end').strip().startswith('local');old=int(fixed.cget('size'));zoom(1);assert int(fixed.cget('size'))==old+1;root.destroy()
    else: root.mainloop()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--snapshot',action='append',default=[]);parser.add_argument('--cli',action='store_true');parser.add_argument('--smoke-gui',action='store_true');args=parser.parse_args()
    w=Workspace()
    try:
        for p in args.snapshot:w.add(p)
        if args.cli:
            print(w.command('list'))
            for key in w.names():print(json.dumps(w.describe(key),ensure_ascii=True))
        else:
            try:
                import tkinter
            except ImportError:
                print('comos-w: Tk unavailable; use --cli or install Python Tk',file=sys.stderr);return 1
            try: gui(w,args.smoke_gui)
            except tkinter.TclError as exc:
                print('comos-w: GUI unavailable: '+str(exc),file=sys.stderr);return 1
    except (ValueError,OSError,RecursionError) as e:print('comos-w: '+str(e),file=sys.stderr);return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
