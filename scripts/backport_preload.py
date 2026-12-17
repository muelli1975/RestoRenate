"""Apply the missing-only preload fix to an existing RestoRenate source directory."""
from pathlib import Path
import ast
import sys


def update(root):
    p = root/'preload_models.py'
    s = p.read_text(encoding='utf-8')
    if 'def verify_local_models' in s:
        s = s[:s.index('def verify_local_models')] + s[s.index('class PreloadDialog'):]
        a = s.index('        self.local_models =')
        s = s[:a] + s[s.index('\n\n',a):]
        a = s.index('        if self.local_models:')
        s = s[:a] + s[s.index('        self.update_total()',a):]
        a = s.index('        unverified =')
        s = s[:a] + """        value = tk.BooleanVar(self, bool(models) and all(
            file_size(contained(self.root, spec['path'])) == spec['size'] for spec in models))
""" + s[s.index('        control = checkbox',a):]
        a = s.index('    def poll_verification(')
        s = s[:a] + s[s.index('    def update_microsoft(',a):]
        a = s.index('        if self.verification_timer is not None:')
        s = s[:a] + s[s.index('        self.total.set(',a):]
        s = s.replace('from queue import Empty, SimpleQueue\n','').replace('from threading import Event, Thread\n','')
    if 'all(setup.valid(spec) for spec in models)' in s:
        s = s.replace('from portable_setup import CPU,', 'from portable_setup import contained, file_size, CPU,')
        s = s.replace('all(setup.valid(spec) for spec in models)',"all(file_size(contained(self.root, spec['path'])) == spec['size'] for spec in models)")
    p.write_text(s,encoding='utf-8')
    p = root/'portable_setup.py'
    s = p.read_text(encoding='utf-8')
    if 'def download_preload_files(self):' in s:
        a = s.index('    def download_preload_files(self):')
        b = s.index('\n    def ',a+10)
        before=s[a:b]
        after=before.replace('self.remaining_download_bytes()', 'sum(missing.values())').replace('        if shutil.disk_usage','        missing = self.remaining_downloads()\n        if shutil.disk_usage')
        after=after.replace('            self.download(spec)',"            if spec['path'] in missing:\n                self.download(spec)")
        assert before!=after and "in missing:" in after
        s=s[:a]+after+s[b:]
        p.write_text(s,encoding='utf-8')
        p=root/'app.py'
        s=p.read_text(encoding='utf-8')
        a=s.index('    def preload(self,');b=s.index('\n    def ',a+10)
        before=s[a:b];after=before.replace('if setup.ready():','if not install and not setup.remaining_downloads() and not setup.runtime_needs_setup():').replace('if not setup.ready():','if setup.runtime_needs_setup():')
        assert before!=after
        s=s[:a]+after+s[b:]
    else:
        p=root/'app.py'
        s=p.read_text(encoding='utf-8')
        a=s.index('            for method, faces, upscaler in requests:',s.index('    def preload(self,'))
        s=s[:a]+'''            # Transfer missing files before validating dependencies for installation.
            for method, faces, upscaler in requests:
                setup = Setup(ROOT, notify=self.notify_setup, transfer=self.show_transfer,
                              cancelled=self.cancelled.is_set, method=method, faces=faces,
                              upscaler=upscaler, compute=compute)
                missing = setup.remaining_downloads()
                specs = list(setup.models) + list(setup.nunchaku_runtime)
                if setup.comfy and not setup.runtime_ready():
                    specs.append(setup.runtime)
                for spec in specs:
                    if spec['path'] in missing:
                        setup.download(spec)
'''+s[a:]
    p.write_text(s,encoding='utf-8')
    for f in ('preload_models.py','portable_setup.py','app.py'):
        ast.parse((root/f).read_bytes())


if __name__ == '__main__':
    update(Path(sys.argv[1]))
