"""Exercise the actual prompt menu, revisions, file picker and transfer without downloading models."""
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / '_internal' if (root / '_internal').is_dir() else root))
import app
from prompt_assistant import PromptAssistant
from methods import DEFAULT_METHOD, UPSCALING


def finish(ui, dialog):
    until = time.monotonic() + 10
    while dialog.busy and time.monotonic() < until:
        ui.window.update()
        time.sleep(.02)
    assert not dialog.busy


with TemporaryDirectory() as temp, patch.object(app, 'SETTINGS', Path(temp) / 'settings.json'):
    win = app.create_window()
    ui = app.Application(win)
    win.deiconify()
    win.update()
    try:
        for language in ('de','en'):
            ui.change_language(language)
            ui.method.set(app.translate(app.METHODS[DEFAULT_METHOD]))
            ui.choose_method()
            before = ui.prompt.get('1.0','end-1c')
            if sys.platform == 'win32':
                ui.prompt_menu.blocks.invoke(0)
            else:
                ui.open_assistant()
            dialog = ui.assistant
            assert isinstance(dialog, PromptAssistant)
            win.update()
            assert dialog.draft.get('1.0','end-1c') == before
            assert dialog.winfo_viewable()
            for width,height in ((475,355),(750,520)):
                dialog.geometry(f'{width}x{height}')
                win.update()
                assert dialog.apply.winfo_rootx() >= dialog.winfo_rootx()
                right = dialog.file_button.winfo_rootx() + dialog.file_button.winfo_width()
                assert right <= dialog.winfo_rootx()+dialog.winfo_width(), (language, dialog.winfo_geometry(), right)
            file = Path(temp)/'custom.gguf'
            file.write_bytes(b'GGUF'+bytes(4)+bytes([1])+bytes(15))
            with patch('prompt_assistant.filedialog.askopenfilename', return_value=str(file)):
                dialog.browse()
            assert dialog.key == 'custom'
            assert ui.config['assistant_gguf'] == str(file.resolve())
            dialog.model.current(1)
            dialog.select_model()
            prompts = []
            def fake(setup, key, custom, cuda, context, cancel):
                assert key == 'gemma'
                prompts.append(context)
                return 'Keep the cyclist. '+context['request']
            with patch('prompt_assistant.generate', side_effect=fake), patch('prompt_assistant.dialogs.askyesno', return_value=True):
                for request in ('Use soft daylight.', 'Use softer shadows.'):
                    dialog.brief.insert('1.0', request)
                    dialog.send.invoke()
                    finish(ui, dialog)
                assert prompts[1]['current_prompt'] == 'Keep the cyclist. Use soft daylight.'
                assert prompts[1]['previous_request'] == 'Use soft daylight.'
                assert ui.prompt.get('1.0','end-1c') == before
                dialog.apply.invoke()
                assert ui.prompt.get('1.0','end-1c') == 'Keep the cyclist. Use softer shadows.'
                assert ui.action is None
            ui.method.set(app.translate(app.METHODS[UPSCALING]))
            ui.choose_method()
            assert not ui.prompt_actions.winfo_ismapped()
            ui.open_assistant()
            assert not ui.assistant.winfo_exists()
    finally:
        ui.close()
