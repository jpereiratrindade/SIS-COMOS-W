# SPDX-License-Identifier: GPL-3.0-only
"""Text-first GUI experiment, inspired by Acme; no text-to-code evaluation."""
import json
import tempfile
from pathlib import Path
from text_workspace import NOTE_KEYS, NoteStore, default_state_dir, inspect, paths


def run(workspace, smoke=False, state_dir=None):
    import tkinter as tk
    from tkinter import ttk, filedialog, font, messagebox
    if smoke:
        with tempfile.TemporaryDirectory(prefix='comos-w-smoke-') as directory:
            return _run(workspace, True, Path(directory)/'state', tk, ttk, filedialog, font, messagebox)
    return _run(workspace, False, state_dir or default_state_dir(), tk, ttk, filedialog, font, messagebox)


def _run(workspace, smoke, state_dir, tk, ttk, filedialog, font, messagebox):
    root = tk.Tk()
    root.title('COMOS-W / Text as Interface / EXP01-W-A')
    width = min(1120, max(640, root.winfo_screenwidth()-80))
    height = min(720, max(420, root.winfo_screenheight()-110))
    root.geometry(f'{width}x{height}'); root.minsize(600,380)
    fixed = font.Font(root=root, font='TkFixedFont'); fixed.configure(size=11)
    bg, ink, tag = '#f5f3e6', '#162b2b', '#c1e3df'
    root.configure(bg=bg)
    store = NoteStore(state_dir)
    try:
        saved = store.load(); initial_status = 'Local first. Notes are saved only on explicit request.'
    except (OSError, ValueError, RecursionError) as exc:
        saved = {k:'' for k in NOTE_KEYS}; initial_status = 'State refused (save disabled): '+str(exc)
    status = tk.StringVar(value=initial_status)
    root.columnconfigure(0, weight=1); root.rowconfigure(1, weight=1)
    toolbar = tk.Frame(root,bg=tag); toolbar.grid(row=0,column=0,sticky='ew')
    tk.Label(toolbar,text='COMOS-W  /  Workspace',bg=tag,fg=ink,font=('TkDefaultFont',12,'bold')).pack(side='left',padx=8)
    tk.Label(toolbar,text='Local • offline observations',bg=tag,fg=ink).pack(side='right',padx=8)
    panes = ttk.Panedwindow(root,orient='horizontal'); panes.grid(row=1,column=0,sticky='nsew')
    left = ttk.Frame(panes,padding=5); right = ttk.Frame(panes,padding=5); panes.add(left,weight=1); panes.add(right,weight=4)
    ttk.Label(left,text='Resources / Namespace').pack(anchor='w')
    frame = ttk.Frame(left); frame.pack(fill='both',expand=True)
    resources = tk.Listbox(frame,width=25,font=fixed,bg=bg,fg=ink,exportselection=False)
    scroll=ttk.Scrollbar(frame,orient='vertical',command=resources.yview); scroll.pack(side='right',fill='y'); resources.configure(yscrollcommand=scroll.set); resources.pack(side='left',fill='both',expand=True)
    row_paths=[]
    vertical=ttk.Panedwindow(right,orient='vertical'); vertical.pack(fill='both',expand=True)
    upper=ttk.Frame(vertical); lower=ttk.Frame(vertical); vertical.add(upper,weight=3); vertical.add(lower,weight=2)
    title=tk.StringVar(value='/local')
    tk.Label(upper,textvariable=title,bg=tag,fg=ink,anchor='w',font=fixed).pack(fill='x')
    def text(parent,**kw):
        f=ttk.Frame(parent); f.pack(fill='both',expand=True)
        w=tk.Text(f,wrap='word',font=fixed,bg=bg,fg=ink,insertbackground=ink,exportselection=False,**kw)
        s=ttk.Scrollbar(f,orient='vertical',command=w.yview); s.pack(side='right',fill='y'); w.configure(yscrollcommand=s.set); w.pack(side='left',fill='both',expand=True)
        return w
    out=text(upper,height=7,state='disabled')
    ttk.Label(lower,text='Documents / editable text, never executable').pack(anchor='w')
    tabs=ttk.Notebook(lower); tabs.pack(fill='both',expand=True)
    documents={}
    for key in NOTE_KEYS:
        tab=ttk.Frame(tabs);tabs.add(tab,text=key.title()); w=text(tab,height=5,undo=True);w.insert('1.0',saved[key]);documents[key]=w
    selected_widget=[None]
    for widget in (out,*documents.values()):
        widget.bind('<ButtonRelease-1>',lambda e: selected_widget.__setitem__(0,e.widget),add='+')
        widget.bind('<KeyRelease>',lambda e: selected_widget.__setitem__(0,e.widget),add='+')
        widget.bind('<FocusIn>',lambda e: selected_widget.__setitem__(0,e.widget),add='+')
    def current_notes(): return {k:w.get('1.0','end-1c') for k,w in documents.items()}
    def output(label,obj):
        title.set(label);out.configure(state='normal');out.delete('1.0','end');out.insert('1.0',obj if isinstance(obj,str) else json.dumps(obj,indent=2,ensure_ascii=True));out.configure(state='disabled')
    def show(path):
        try:
            output(path,inspect(workspace,path));status.set('Observation only. No execution or remote connection.');return True
        except (OSError,ValueError,RecursionError) as exc:
            status.set('Refused: '+str(exc));return False
    def refresh():
        resources.delete(0,'end');row_paths[:]=paths(workspace)
        for p in row_paths:
            label=p
            if p.startswith('/nodes/'):
                k=p.split('/')[-1];label='  '+workspace.describe(k)['observation']['hostname']+' ['+k[-8:]+']'
            elif p.startswith('/local/'):label='  '+p.split('/')[-1]
            resources.insert('end',label)
    def select(_=None):
        idx=resources.curselection()
        if idx:show(row_paths[idx[0]])
    def inspect_selection(_=None):
        widget=selected_widget[0]
        try:
            if widget is None:raise ValueError('select a resource path in a text pane first')
            selection=widget.get('sel.first','sel.last').strip()
            if len(selection)>128:raise ValueError('selection exceeds path limit')
            return show(selection)
        except (tk.TclError,ValueError) as exc:status.set('Select one resource path first.');return False
    def save(_=None):
        nonlocal saved
        try:
            notes=current_notes();store.save(notes);saved=notes;status.set('Notes saved locally.');return True
        except (OSError,ValueError,RecursionError) as exc:status.set('Save refused: '+str(exc));return False
    def close():
        if current_notes()!=saved and not messagebox.askyesno('Unsaved notes','Discard unsaved changes and close?',parent=root):return
        root.destroy()
    def load():
        p=filedialog.askopenfilename(title='Import offline snapshot',filetypes=[('JSON','*.json'),('All files','*')])
        if p:
            try:
                k=workspace.add(p);refresh();show('/nodes/'+k);status.set('Imported: unverified, availability unknown.')
            except (OSError,ValueError,RecursionError) as exc:status.set('Refused: '+str(exc))
    def zoom(delta):
        fixed.configure(size=max(8,min(24,int(fixed.cget('size'))+delta)));return 'break'
    ttk.Button(left,text='Inspect resource',command=select).pack(fill='x')
    ttk.Button(left,text='Import snapshot…',command=load).pack(fill='x')
    ttk.Button(left,text='Inspect selected text',command=inspect_selection).pack(fill='x')
    ttk.Button(left,text='Save notes',command=save).pack(fill='x')
    buttons=ttk.Frame(left);buttons.pack(fill='x');ttk.Button(buttons,text='Text +',command=lambda:zoom(1)).pack(side='left',fill='x',expand=True);ttk.Button(buttons,text='Text −',command=lambda:zoom(-1)).pack(side='left',fill='x',expand=True)
    line=ttk.Frame(root,padding=5);line.grid(row=2,column=0,sticky='ew');line.columnconfigure(1,weight=1)
    ttk.Label(line,text='Command:').grid(row=0,column=0);entry=ttk.Entry(line);entry.grid(row=0,column=1,sticky='ew',padx=6)
    def execute(_=None):
        try:
            cmd=entry.get().strip()
            if cmd.startswith('inspect '):show(cmd[8:]);return
            if cmd=='help':output('Help',workspace.command('help')+' | inspect PATH\n\n'+ '\n'.join(row_paths))
            else:output('Command output',workspace.command(cmd));refresh()
            status.set('Local command completed.')
        except (OSError,ValueError,RecursionError) as exc:status.set('Refused: '+str(exc))
    ttk.Button(line,text='Run explicit command',command=execute).grid(row=0,column=2)
    ttk.Label(line,textvariable=status,wraplength=width-25).grid(row=1,column=0,columnspan=3,sticky='w')
    entry.bind('<Return>',execute);resources.bind('<Double-Button-1>',select);resources.bind('<Return>',select)
    root.bind('<Control-s>',lambda _: (save(),'break')[1]);root.bind('<Control-plus>',lambda _:zoom(1));root.bind('<Control-equal>',lambda _:zoom(1));root.bind('<Control-minus>',lambda _:zoom(-1));root.bind('<Control-i>',lambda _: (inspect_selection(),'break')[1]);root.protocol('WM_DELETE_WINDOW',close)
    refresh();show('/local');status.set(initial_status);entry.focus_set()
    if smoke:
        root.update_idletasks();assert show('/local/cpu');assert 'cpu_online' in out.get('1.0','end')
        doc=documents['research'];doc.insert('1.0','/local/memory');doc.tag_add('sel','1.0','end-1c');selected_widget[0]=doc;assert inspect_selection();assert 'physical_bytes' in out.get('1.0','end')
        doc.delete('1.0','end');doc.insert('1.0','local | sh');doc.tag_add('sel','1.0','end-1c');assert not inspect_selection();assert save();assert NoteStore(state_dir).load()['research']=='local | sh'
        old=int(fixed.cget('size'));zoom(1);assert int(fixed.cget('size'))==old+1;root.destroy()
    else:
        try:root.mainloop()
        except KeyboardInterrupt:root.destroy();raise
