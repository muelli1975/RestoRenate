"""Apply the dialog-only change to the actual source shipped in each platform package."""
import ast
from pathlib import Path
import shutil


def include_view(source):
    tree = ast.parse(source)
    first = next(n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
                 and not (isinstance(n, ast.ImportFrom) and n.module == '__future__'))
    lines = source.splitlines(keepends=True)
    lines.insert(first.lineno - 1, 'import download_view\n')
    return ''.join(lines)


def fit_file_rows(source):
    source = source.replace('download_view.DownloadList(footer,', 'download_view.PreloadDownloadList(footer,')
    marker = '        if height > limit:\n            bar = ttk.Scrollbar(viewport,'
    if marker in source:
        start = source.index(marker)
        end = start + len('        if height > limit:\n')
        lines = []
        for line in source[end:].splitlines(keepends=True):
            if line.strip() and not line.startswith('            '):
                break
            lines.append(line[4:] if line.strip() else line)
            end += len(line)
        source = (source[:start] + ''.join(lines)
                  + '        self.download_list.share_space(canvas, bar, limit)\n' + source[end:])
    # The outer top gap must align the scrollbar with the two model panels.
    source = source.replace("viewport.pack(fill='both', expand=True, padx=14)",
                            "viewport.pack(fill='both', expand=True, padx=14, pady=(12, 0))")
    source = source.replace("tk.Frame(canvas, bg=APP_BG, pady=12)", "tk.Frame(canvas, bg=APP_BG)")
    return source.replace("bottom - top - footer.winfo_reqheight() - 64)",
                          "bottom - top - footer.winfo_reqheight() - 64 - 12)")


def fit_preload(s):
    if 'options = tk.Frame(self, bg=APP_BG,' in s:
        a = s.index('        options = tk.Frame(self, bg=APP_BG,')
        b = s.index('\n', s.index('        options.pack(', a))
        s = s[:a] + ("        viewport = download_view.SelectionViewport(self, APP_BG)\n"
                     "        options = viewport.content") + s[b:]
        end = s.index('\n    def ', s.index('        actions = tk.Frame(footer'))
        s = s[:end].rstrip() + '\n        viewport.fit(footer)\n' + s[end:]
    if '        viewport.fit(footer)\n' in s and '        viewport.fit(footer)\n        self.update_idletasks()' not in s:
        s = s.replace('        self.transient(parent)', '        self.withdraw()\n        self.transient(parent)', 1)
        s = s.replace('        viewport.fit(footer)\n', '''        viewport.fit(footer)
        self.update_idletasks()
        self.geometry(f"{self.winfo_reqwidth()}x{self.winfo_reqheight()}")
        self.deiconify()
''', 1)
    # Align the model viewport with the fixed footer in versions using a native canvas.
    s = s.replace("viewport.pack(fill='both', expand=True)", "viewport.pack(fill='both', expand=True, padx=14)")
    s = s.replace("options = tk.Frame(canvas, bg=APP_BG, padx=14, pady=12)",
                  "options = tk.Frame(canvas, bg=APP_BG, pady=12)")
    if 'download_view.refresh_download_caption(self)' not in s:
        s = s.replace('        self.transient(parent)', '        download_view.refresh_download_caption(self)\n        self.transient(parent)', 1)
    # A mapped native dialog can already be visible when its constructor returns.
    # Waiting for a second visibility event would postpone the modal grab.
    return s.replace('\n    dialog.wait_visibility()\n',
                     '\n    if not dialog.winfo_viewable():\n        dialog.wait_visibility()\n')


def update(code, view):
    shutil.copyfile(view, code / 'download_view.py')
    p = code / 'app.py'
    if 'return download_view.confirm(self.window, rows,' in p.read_text(encoding='utf-8-sig'):
        selection = code / 'preload_models.py'
        source = selection.read_text(encoding='utf-8-sig')
        assert 'self.download_list.update_rows(rows)' in source
        selection.write_text(fit_file_rows(fit_preload(source)), encoding='utf-8')
        return
    s = include_view(p.read_text(encoding='utf-8-sig'))
    a = s.index('    def approve_setup(')
    b = s.index('\n    def ', a + 5)
    header = s[a:s.index('\n', a)]
    method = header + '\n'
    if 'downloads' not in header:
        method += '        downloads = setup.remaining_downloads()\n'
    method += '''        rows = download_view.component_rows(downloads)
        if setup.comfy and setup.runtime is None and not setup.runtime_ready():
            rows.append(('ComfyUI · Python', None))
        return download_view.confirm(self.window, rows, self.language, translate(METHODS[setup.method]))
'''
    s = s[:a] + method + s[b:]
    if "elif kind == 'approve_download':" in s:
        a = s.index('messagebox.askyesno(', s.index("elif kind == 'approve_download':"))
        b = s.index('                    answer.put(', a)
        s = s[:a] + 'download_view.confirm(\n                        self.window, [(name, amount)], self.language)\n' + s[b:]
    ast.parse(s)
    p.write_text(s, encoding='utf-8')
    p = code / 'preload_models.py'
    s = include_view(p.read_text(encoding='utf-8-sig'))
    s = fit_preload(s)
    a = s.index('        self.total', s.index('footer ='))
    s = s[:a] + '''        language = 'en' if translate('Abbrechen') == 'Cancel' else 'de'
        self.download_list = download_view.DownloadList(footer, language)
        self.download_list.pack(fill='x', pady=(0, 3))
''' + s[a:]
    a = s.index('        self.total.set(', s.index('    def update_total('))
    b = s.index('        self.submit.configure', a)
    device = 'device' if '        device = ' in s[s.index('    def update_total('):a] else 'compute_label(self.compute)'
    s = s[:a] + '''        rows = download_view.component_rows(remaining)
        if runtime is not None and runtime[0] is None and not runtime[1]:
            rows.append(('ComfyUI · Python', None))
        self.download_list.update_rows(rows)
        status = translate('Berechnung: {0}', DEVICE)
        if not rows:
            status += ' · ' + translate('Keine Downloads erforderlich' if requests else 'Keine Auswahl')
        self.total.set(status)
'''.replace('DEVICE', device) + s[b:]
    ast.parse(s)
    p.write_text(fit_file_rows(s), encoding='utf-8')
    p = code / 'prompt_assistant.py'
    if p.exists():
        s = include_view(p.read_text(encoding='utf-8-sig'))
        a = s.index('        remaining = sum(setup.remaining_downloads(files)')
        b = s.index('            return', a)
        s = s[:a] + '''        rows = download_view.component_rows(setup.remaining_downloads(files))
        if rows and not download_view.confirm(self, rows, app.language, self.device.get()):
''' + s[b:]
        ast.parse(s)
        p.write_text(s, encoding='utf-8')
