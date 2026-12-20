"""Exercise the controls and mixed-cache scheduling from the extracted package."""
from pathlib import Path
import hashlib
import sys
import tempfile
from threading import Event
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import Mock, patch

code, version = Path(sys.argv[1]).resolve(), sys.argv[2]
sys.path.insert(0, str(code))
import portable_setup as backend
import app_dialogs
from language import configure_language
import preload_models


def transfer_overlap():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        local = root/'present.bin'
        local.write_bytes(b'local data')
        missing = root/'missing.bin'
        specs = [dict(path=p.name, size=len(data), sha256=hashlib.sha256(data).hexdigest())
                 for p, data in ((local,local.read_bytes()),(missing,b'new data'))]
        checking, transferring = Event(), Event()
        setup = SimpleNamespace(root=root, upscaler='', compute=backend.CPU, nunchaku_runtime=[],
                                comfy=False, models=specs, check=lambda: None, ready=lambda:False,
                                valid=lambda spec:spec['path'] in verified, ensure_color_runtime=lambda:None,
                                remaining_download_bytes=lambda:8, remaining_downloads=lambda:{missing.name:8})
        verified = set()
        setup.mark = lambda spec: verified.add(spec['path'])
        def digest(path, spec):
            checking.set()
            assert transferring.wait(8), 'Known missing transfer waited for the local digest'
            data = path.read_bytes()
            return hashlib.sha256(data), len(data)
        def download(spec):
            if setup.valid(spec):
                return
            assert spec['path'] == missing.name
            transferring.set()
            assert checking.wait(8), 'Local verification did not overlap the transfer'
            missing.write_bytes(b'new data')
            setup.mark(spec)
        setup.digest, setup.download = digest, download
        backend.Setup.ensure(setup)
        assert verified == {local.name,missing.name}


def window_checks():
    root = tk.Tk()
    root.update()
    try:
        for locale in ('de', 'en'):
            configure_language(locale)
            for scale in (1, 1.5):
                root.tk.call('tk','scaling', scale*96/72)
                def respond(dialog, *_):
                    root.update()
                    cancel = dialog.initial_focus
                    accept = cancel.master.children['accept']
                    assert cancel.winfo_rootx() < accept.winfo_rootx()
                    ok = accept if confirm else cancel
                    ok.focus_force()
                    root.update()
                    ok.event_generate('<Return>')
                for confirm in (False,True):
                    with patch.object(app_dialogs.ActionDialog,'wait_window',respond):
                        assert app_dialogs.askyesno('Test','Test',parent=root,language=locale,
                                                   action=('Speichern','Save')) == confirm
                if version == '1.0':
                    continue
                cancel_worker = Mock()
                window = preload_models.PreloadProgress(root,cancel_worker,lambda:None)
                positions=[]
                for name in ['short.bin','modellkomponente_'*18+'.safetensors','short.bin']:
                    window.update_status('Download',name,50)
                    root.update()
                    positions.append((window.winfo_width(),window.winfo_height(),
                                      window.progress.winfo_rooty(),window.cancel_button.winfo_rooty()))
                    assert window.details.full_text == name
                assert len(set(positions)) == 1, positions
                window.ask('Zusatz.bin',1000,Mock())
                root.update()
                assert window.dismiss_button.winfo_rootx() < window.cancel_button.winfo_rootx() < window.approve_button.winfo_rootx()
                window.dismiss_button.invoke()
                assert window.state()=='withdrawn'
                cancel_worker.assert_not_called()
                window.show()
                window.cancel_button.invoke()
                cancel_worker.assert_called_once()
                window.destroy()
    finally:
        root.destroy()


transfer_overlap()
window_checks()
