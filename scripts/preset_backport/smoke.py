"""Exercise the actual preset actions in freshly extracted historical packages."""
import json
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

package = Path(sys.argv[1]).resolve()
code = package / '_internal' if (package / '_internal/app.py').is_file() else package
sys.path.insert(0, str(code))
import app

with tempfile.TemporaryDirectory() as work:
    app.SETTINGS = Path(work) / 'settings.json'
    app.SETTINGS.write_text(json.dumps({'presets': {'Obsolete': 'old'}, 'processing_presets': {}}))
    window = tk.Tk()
    gui = app.Application(window)
    assert 'Obsolete' not in gui.custom
    gui.prompt.configure(state='normal')
    gui.prompt.delete('1.0', 'end')
    gui.prompt.insert('1.0', 'Preserve fine fabric detail.')
    with patch.object(app.simpledialog, 'askstring', return_value='Fabric'):
        gui.save_preset()
        gui.save_processing_preset()
    dest = app.SETTINGS.parent
    assert (dest / 'prompts/Fabric.txt').read_text(encoding='utf-8') == 'Preserve fine fabric detail.'
    record = json.loads((dest / 'presets/Fabric.json').read_text(encoding='utf-8'))
    assert record['method'] == gui.current_method
    settings = json.loads(app.SETTINGS.read_bytes())
    assert 'presets' not in settings and 'processing_presets' not in settings
    (dest / 'presets/Fabric.json').rename(dest / 'presets/Shared.json')
    # A fresh application must read a file copied or renamed outside the GUI.
    second = tk.Toplevel(window)
    reopened = app.Application(second)
    assert reopened.processing_presets['Shared'] == record
    assert reopened.custom['Fabric'] == 'Preserve fine fabric detail.'
    with patch.object(app.messagebox, 'askyesno', return_value=True):
        reopened.delete_processing_preset('Shared')
    assert not (dest / 'presets/Shared.json').exists()
    window.destroy()
