"""Apply the release-specific parts of the dialog and transfer update."""
import ast
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]


def change(text, before, after):
    if before not in text:
        raise ValueError(f'Unrecognized release code: {before}')
    return text.replace(before, after)


def old_actions(source):
    actions = {'offer_cpu_fallback': ('Auf CPU wechseln', 'Switch to CPU'),
               'clear_history': ('Verlauf löschen', 'Clear history'),
               'save_preset': ('Ersetzen', 'Replace'),
               'save_processing_preset': ('Ersetzen', 'Replace'),
               'delete_processing_preset': ('Löschen', 'Delete'),
               'close': ('Beenden und schließen', 'Stop and close')}
    source = re.sub(r'^from tkinter import (.*\bmessagebox\b.*)$',
                    lambda m: 'from tkinter import ' + ', '.join(n for n in m[1].split(', ')
                                                                 if n not in ('messagebox','simpledialog')) +
                              '\nimport app_dialogs as messagebox', source, flags=re.M)
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    def pos(line, column):
        return offsets[line-1] + len(lines[line-1].encode()[:column].decode())
    edits = []
    for func in ast.walk(ast.parse(source)):
        if not isinstance(func, ast.FunctionDef):
            continue
        for call in ast.walk(func):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                continue
            if call.func.attr not in ('askyesno','askstring') or not isinstance(call.func.value, ast.Name):
                continue
            if call.func.value.id not in ('simpledialog','messagebox'):
                continue
            lo,hi = pos(call.lineno,call.col_offset),pos(call.end_lineno,call.end_col_offset)
            original = source[lo:hi].replace('simpledialog.askstring','messagebox.askstring')
            original = re.sub(r'\bdefault\s*=\s*messagebox\.NO,\s*', '', original)
            suffix = 'language=self.language'
            if call.func.attr == 'askyesno':
                action = actions[func.name]
                if 'löschen?' in original.casefold() and func.name.startswith('save_'):
                    action = ('Löschen', 'Delete')
                suffix += ', action=' + repr(action)
            edits.append((lo,hi,original[:-1].rstrip().rstrip(',')+', '+suffix+')'))
    for lo,hi,new in sorted(set(edits),reverse=True):
        source=source[:lo]+new+source[hi:]
    return source


def oldest_app(source):
    source = change(source, '        downloads = setup.remaining_downloads()\n        rows =',
                    '        downloads = setup.remaining_downloads()\n        setup.approved_limits = dict(downloads)\n        rows =')
    source = change(source,"        requests = choose_preloads(self.window,", "        limits = {}\n        requests = choose_preloads(self.window,")
    source = change(source,'self.effective_upscaler(), self.faces.get(), self.supports_nunchaku())',
                    'self.effective_upscaler(), self.faces.get(), self.supports_nunchaku(), approved=limits)')
    source = change(source,"self.preload, requests, self.active_compute)", "self.preload, requests, self.active_compute, limits)")
    source = change(source,'def preload(self, requests, compute):','def preload(self, requests, compute, limits=None):')
    a=source.index('    def preload(self,'); b=source.index('\n    def ',a+8)
    block=source[a:b].replace('upscaler=upscaler, compute=compute)','upscaler=upscaler, compute=compute, download_limits=limits, confirm_download=self.confirm_additional_download)')
    block=block.replace("                for spec in specs:\n                    if spec['path'] in missing:\n                        setup.download(spec)",
                        "                from transfer_order import prepare_transfers\n                prepare_transfers(setup, specs, missing)")
    source=source[:a]+block+source[b:]
    source=change(source,'self.work, self.current_method, self.faces.get(), job, upscaler)','self.work, self.current_method, self.faces.get(), job, upscaler, getattr(setup, "approved_limits", {}))')
    source=change(source,'def work(self, method, faces, job, upscaler=None):','def work(self, method, faces, job, upscaler=None, limits=None):')
    a=source.index('    def work(self,'); b=source.index('            paths = setup.ensure()',a)
    block=source[a:b]; i=block.rindex(')');block=block[:i]+', download_limits=limits, confirm_download=self.confirm_additional_download'+block[i:]
    source=source[:a]+block+source[b:]
    source=change(source,'    def poll(self):','''    def confirm_additional_download(self, name, size):
        answer = Queue()
        self.events.put(('extra_download', (name, size, answer)))
        while not self.cancelled.is_set():
            try:
                return answer.get(timeout=.1)
            except Empty:
                continue
        return False

    def poll(self):''')
    return change(source,"                if kind == 'status' and",'''                if kind == 'extra_download':
                    name, size, answer = value
                    answer.put(not self.cancelled.is_set() and download_view.confirm(
                        self.window, [(name, size)], self.language))
                elif kind == 'status' and''')


def setup_order(source, oldest):
    source=source.replace('import hashlib','from transfer_order import prepare_transfers\nimport hashlib',1)
    if oldest:
        a=source.index('    def __init__(',source.index('class Setup:')); b=source.index('):',a)
        source=source[:b]+', download_limits=None, confirm_download=None'+source[b:]
        source=change(source,'        self.notify, self.transfer, self.cancelled =','        self.download_limits = dict(download_limits or {})\n        self.confirm_download = confirm_download\n        self.notify, self.transfer, self.cancelled =')
        source=change(source,'    def stream(self, spec, part, sha, offset, attempt):','''    def check_download(self, spec, size):
        if self.confirm_download and size > self.download_limits.get(spec['path'], 0):
            if not self.confirm_download(Path(spec['path']).name, size):
                raise SetupCancelled(translate('Einrichtung abgebrochen.'))
            self.download_limits[spec['path']] = size

    def stream(self, spec, part, sha, offset, attempt):
        self.check_download(spec, spec['size'] - offset)''')
        source=change(source,'            elif status == 200:\n                end = size','            elif status == 200:\n                self.check_download(spec, size)\n                end = size')
    a=source.index('        # Copying to another filesystem',source.index('    def ensure(self):'))
    b=source.index('        runtime_missing = ',a)
    old=source[a:b];source=source[:a]+source[b:]
    before="        if runtime_missing and UNIX_RUNTIME:"
    i=source.index(before,a)
    spec_expr='self.download_specs()' if '    def download_specs(' in source else 'self.models + self.nunchaku_runtime + ([self.runtime] if runtime_missing and self.runtime else [])'
    # Adoption of an already downloaded archive may require hashing several GB.
    adoption='        if runtime_missing and not UNIX_RUNTIME:\n            self.adopt_runtime_archive(self.runtime)\n'
    originally_adopted=adoption in source[a:i]
    if originally_adopted:
        source=source[:a]+source[a:i].replace(adoption,'')+source[i:]
        i=source.index(before,a)
    source=source[:i]+f'        prepare_transfers(self, {spec_expr}, self.remaining_downloads())\n'+old+(adoption if originally_adopted else '')+source[i:]
    a=source.index('            for spec in self.models:',source.index('    def ensure(self):'))
    return source[:a]+'            prepare_transfers(self, self.models, self.remaining_downloads())\n'+source[a:]


def preload(source, oldest):
    if oldest:
        source=change(source,'supports_nunchaku):\n    dialog = PreloadDialog','supports_nunchaku, *, approved=None):\n    dialog = PreloadDialog')
        source=change(source,'        rows = download_view.component_rows(remaining)','        self.quoted = dict(remaining)\n        rows = download_view.component_rows(remaining)')
        source=change(source,'    return dialog.result','    if dialog.result and approved is not None:\n        approved.update(dialog.quoted)\n    return dialog.result')
    else:
        source=source.replace('import download_view','import download_view\nfrom progress_text import ProgressText',1)
        source=re.sub(r"tk.Label\(panel, bg=PANEL_BG, fg=(TEXT|MUTED), anchor='n?w', justify='left', wraplength=424\)",r'ProgressText(panel, bg=PANEL_BG, fg=\1)',source)
        source=change(source,'self.status.configure(text=text)','self.status.set_text(text)')
        source=change(source,'self.details.configure(text=detail)','self.details.set_text(detail)')
        source=change(source,"self.dismiss_button.pack(side='right')","self.dismiss_button.pack(side='left')")
        source=change(source,"self.approve_button.pack(side='left')","self.approve_button.pack(side='right', before=self.cancel_button)")
        source=change(source,"self.dismiss_button.configure(text=translate('Schließen'))","self.dismiss_button.pack_forget()\n        self.dismiss_button.pack(side='right')\n        self.dismiss_button.configure(text=translate('Schließen'))")
    a=source.index("        self.submit = ttk.Button(actions,");b=source.index("        self.bind('<Escape>'",a)
    lines=source[a:b].splitlines()
    cancel=next(line for line in lines if "text=translate('Abbrechen')" in line)
    source=source[:a]+cancel.replace('ttk.Button','cancel = ttk.Button').split('.pack(')[0]+'\n'+'\n'.join(line for line in lines if line!=cancel)+"\n        cancel.pack(side='right', padx=6)\n"+source[b:]
    source=change(source,"        self.bind('<Return>', lambda event: self.apply())","        for button in actions.winfo_children():\n            if isinstance(button, ttk.Button):\n                for key in ('<Return>', '<KP_Enter>'):\n                    button.bind(key, download_view.activate_button)")
    return source


def update(code, version):
    for name in ('transfer_order.py','app_dialogs.py',*(('progress_text.py',) if version!='1.0' else ())):
        target=code/name
        if target.resolve() != (HERE/name).resolve():
            shutil.copyfile(HERE/name,target)
    for name in ('portable_setup.py','preload_models.py','app.py','bootstrap.py','crop_dialog.py','assistant_backend.py'):
        p=code/name
        if not p.exists():
            continue
        s=p.read_text(encoding='utf-8-sig')
        oldest=version=='1.0'
        if name=='portable_setup.py':
            s=setup_order(s,oldest)
        elif name=='preload_models.py':
            s=preload(s,oldest)
        elif name=='app.py':
            if re.search(r'^from tkinter import .*\bmessagebox\b', s, re.M):
                s=old_actions(s)
            if oldest:
                s=oldest_app(s)
        elif name=='crop_dialog.py':
            s=s.replace('from tkinter import messagebox, ttk','from tkinter import ttk\nimport app_dialogs as messagebox')
        elif name=='bootstrap.py':
            s=s.replace('from tkinter import messagebox','import app_dialogs as messagebox')
            a=s.index("        messagebox.showerror('RestoRenate'")
            s=s[:a]+'''        import tkinter as tk
        owner = tk._default_root
        if owner is None:
            owner = tk.Tk()
            owner.withdraw()
        if sys.platform == 'win32':
            owner.iconbitmap(default=str(ROOT/'assets/restorenate.ico'))
'''+s[a:].replace('launcher_error.log.\'))', "launcher_error.log.'), parent=owner)",1)
        else:
            needle='        for spec in files:\n            setup.download(spec)'
            if needle in s:
                s=s.replace('    model = local_gguf(setup.download(model_spec)', '    from transfer_order import prepare_transfers\n    specs = [*([model_spec] if model_spec else []), *runtime]\n    prepare_transfers(setup, specs, setup.remaining_downloads(specs))\n    model = local_gguf(setup.download(model_spec)')
                s=s.replace(needle,'        from transfer_order import prepare_transfers\n        prepare_transfers(setup, files, setup.remaining_downloads(files))\n'+needle)
        ast.parse(s)
        p.write_text(s,encoding='utf-8')
