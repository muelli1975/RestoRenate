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


def update(code, view):
    shutil.copyfile(view, code / 'download_view.py')
    p = code / 'app.py'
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
    p.write_text(s, encoding='utf-8')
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
