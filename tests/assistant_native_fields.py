"""Exercise the controls from an extracted Linux or macOS package."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / '_internal'))
import app

with TemporaryDirectory() as temp, patch.object(app, 'SETTINGS', Path(temp) / 'settings.json'):
    win = app.create_window()
    ui = app.Application(win)
    try:
        win.deiconify()
        for language in ('de', 'en'):
            ui.change_language(language)
            ui.method.set(app.translate(app.METHODS[app.DEFAULT_METHOD]))
            ui.choose_method()
            ui.assistant_button.invoke()
            dialog = ui.assistant
            win.update()
            assert tuple(dialog.device['values']) == ('CPU',)
            for size in ('475x355', '750x520'):
                dialog.geometry(size)
                win.update()
                for field in (dialog.draft, dialog.brief):
                    field.delete('1.0', 'end')
                    win.update()
                    width = field.winfo_width()
                    bar = field.scrollbar
                    assert bar.winfo_ismapped()
                    assert field.winfo_rootx() + width == bar.winfo_rootx()
                    assert bar.winfo_rootx() + bar.winfo_width() == field.master.winfo_rootx() + field.master.winfo_width()
                    assert (bar.winfo_rooty(), bar.winfo_height()) == (field.winfo_rooty(), field.winfo_height())
                    field.focus_force()
                    win.update()
                    assert win.focus_get() is field
                    assert str(field.cget('highlightcolor')) == app.GOLD_LIGHT
                    field.insert('1.0', 'line\n' * 100)
                    win.update()
                    assert field.scrollbar.winfo_ismapped() and field.winfo_width() == width
            dialog.close()
    finally:
        ui.close()
