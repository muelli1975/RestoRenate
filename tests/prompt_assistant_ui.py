"""Exercise the actual prompt menu, revisions, file picker and transfer without downloading models."""
from pathlib import Path
import sys
import hashlib
from queue import Queue
import shutil
import time
from tkinter import Label, font, ttk
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest.mock import patch

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / '_internal' if (root / '_internal').is_dir() else root))
import app
from prompt_assistant import PromptAssistant
from portable_paths import CODE
from assistant_backend import AssistantPreload
from preload_models import PreloadDialog
from methods import DEFAULT_METHOD, UPSCALING
from theme import BORDER, DISABLED, GOLD, GOLD_LIGHT


def finish(ui, dialog):
    until = time.monotonic() + 10
    while dialog.busy and time.monotonic() < until:
        ui.window.update()
        time.sleep(.02)
    assert not dialog.busy


def check_model_menu(dialog, language):
    menu = dialog.model_menu
    if sys.platform == 'win32':
        from native_popup import capture_popup
        destination = root.parent / f'assistant-menu-{language}-{dialog.key}.png'
        capture_popup(menu, destination)
        from PIL import Image, ImageChops, ImageColor
        from theme import GOLD_LIGHT
        with Image.open(destination) as shot:
            marks = shot.convert('RGB').crop((0, 0, 22, shot.height))
            assert ImageColor.getrgb(GOLD_LIGHT) in set(marks.getdata()), destination
        if dialog.key == 'gemma':
            with Image.open(root.parent / f'assistant-menu-{language}-qwen.png') as qwen, Image.open(destination) as gemma:
                assert qwen.size == gemma.size
                # Both menu layouts have the same labels. The indicator must visibly move between rows.
                changes = ImageChops.difference(qwen.convert('RGB'), gemma.convert('RGB'))
                margin = changes.crop((0, 0, min(22, changes.width), changes.height))
                rows = [y for y in range(margin.height) if margin.crop((0, y, margin.width, y + 1)).getbbox()]
                assert rows and any(b - a > 2 for a, b in zip(rows, rows[1:])), (destination, rows)
    else:
        dialog.tk.call(menu.cget('postcommand'))
    assert not dialog.model.bind('<Enter>')
    selected = []
    for index in range(menu.index('end') + 1):
        if menu.type(index) == 'radiobutton':
            assert int(menu.entrycget(index, 'indicatoron')) == 1
            if dialog.getvar(menu.entrycget(index, 'variable')) == menu.entrycget(index, 'value'):
                selected.append(menu.entrycget(index, 'label'))
    assert selected == [dialog.model_label.get()], (selected, dialog.model_label.get())


def check_model_caption(dialog, expected):
    dialog.update_idletasks()
    button = dialog.model
    assert dialog.model_label.get() == expected
    style = ttk.Style(button)
    face = font.Font(root=button, font=style.lookup(button.cget('style'), 'font') or 'TkDefaultFont')
    y = button.winfo_height() // 2
    visible = sum(button.identify(x, y).endswith('label') for x in range(button.winfo_width()))
    assert visible >= face.measure(expected), (expected, visible, face.measure(expected))


def check_assistant_preloads(ui, directory, language):
    directory.mkdir()
    for filename in ('download_manifest.json', 'method_downloads.json', 'constraints-comfy-unix.txt'):
        shutil.copyfile(CODE / filename, directory / filename)
    device = 'NVIDIA (CUDA)' if language == 'de' else 'CPU'
    originals = {key: AssistantPreload(key, device).files() for key in ('qwen', 'gemma')}
    assert originals['qwen'][1:] == originals['gemma'][1:]
    assert ('cuda' in originals['qwen'][1]['path']) == (device != 'CPU')
    assert all(specs[0]['path'].endswith('.gguf') for specs in originals.values())

    # Use the shipped paths and separate tiny payloads to exercise resume, hashes and deduplication.
    data = {s['path']: s['path'].encode() for specs in originals.values() for s in specs}
    def assets(key, cuda):
        assert cuda == (device != 'CPU')
        files = [dict(s, size=len(data[s['path']]), sha256=hashlib.sha256(data[s['path']]).hexdigest())
                 for s in originals[key]]
        return files[0], files[1:]
    qwen = originals['qwen'][0]['path']
    part = directory / (qwen + '.part')
    part.parent.mkdir(parents=True)
    part.write_bytes(data[qwen][:7])
    transfers = []
    def transfer(setup, spec, part, digest, offset, attempt):
        path = spec['path']
        transfers.append((path, offset))
        tail = data[path][offset:]
        with part.open('ab') as stream:
            stream.write(tail)
        digest.update(tail)
        return digest, offset + len(tail)

    with patch('assistant_backend.assets', side_effect=assets):
        dialog = PreloadDialog(ui.window, directory, app.CPU, False, device)
        try:
            dialog.select_all(False)
            for request, selected in dialog.assistants.items():
                selected.set(True)
            dialog.update_total()
            selected = dialog.selection()
            assert [r.key for r in selected] == ['qwen', 'gemma']
            quoted = dialog.quoted_downloads.copy()
            assert quoted == {path: len(content) - (7 if path == qwen else 0) for path, content in data.items()}
            assert device in dialog.total.get()
        finally:
            dialog.destroy()
        failures = []
        with patch.object(ui, 'preload_cancelled', Event()), patch.object(ui, 'events', Queue()), \
                patch.object(app, 'ROOT', directory), patch.object(app.Setup, 'stream', transfer):
            ui.preload(selected, app.CPU, quoted, failures)
            assert not failures, failures
            assert len(transfers) == len(data) and (qwen, 7) in transfers
            assert all((directory / path).read_bytes() == contents for path, contents in data.items())
            assert list(ui.events.queue)[-1] == ('preload_stage_done', ([], app.CPU, quoted, []))
        dialog = PreloadDialog(ui.window, directory, app.CPU, False, device)
        try:
            assert all(var.get() for var in dialog.assistants.values())
            assert not dialog.quoted_downloads
            dialog.select_all(False)
            assert not dialog.selection()
        finally:
            dialog.destroy()


def check_running_job(ui):
    prior_compute = ui.active_compute
    ui.active_compute = app.NVIDIA
    ui.action = 'run'
    ui.busy(True)
    with patch.object(app, 'nvidia_driver_available', return_value=True):
        if sys.platform == 'win32':
            assert ui.assistant_button.instate(['!disabled'])
            ui.assistant_button.invoke()
        else:
            ui.open_assistant()
    dialog = ui.assistant
    assert dialog.winfo_exists() and not ui.window.grab_current()
    ran = Event()

    def inference(setup, key, custom, cuda, context, cancel, *, gpu):
        with gpu:
            ran.set()
            return context['request']

    try:
        with patch('prompt_assistant.generate', side_effect=inference), patch.object(ui.backend, 'close') as close, \
                patch('prompt_assistant.download_view.confirm', return_value=True):
            with ui.gpu_turn(Event(), lambda _: None):
                dialog.device.set('NVIDIA (CUDA)')
                dialog.brief.insert('1.0', 'Keep the original colors.')
                dialog.submit()
                until = time.monotonic() + 5
                while dialog.status.get() != app.translate('Warte auf die laufende Bildberechnung …') and time.monotonic() < until:
                    ui.window.update()
                    time.sleep(.02)
                assert dialog.status.get() == app.translate('Warte auf die laufende Bildberechnung …')
                assert not ran.is_set()
                close.assert_not_called()
                dialog.send.invoke()
                finish(ui, dialog)
                assert not ran.is_set()
                close.assert_not_called()
                dialog.device.set('CPU')
                dialog.submit()
                finish(ui, dialog)
                assert ran.is_set()
                close.assert_not_called()
                dialog.apply.invoke()
                assert ui.prompt.get('1.0', 'end-1c') == 'Keep the original colors.'
                assert ui.action == 'run'
            waiting, acquired = Event(), Event()

            def image_work():
                with ui.gpu_turn(Event(), lambda _: waiting.set()):
                    acquired.set()
            with ui.gpu_turn(Event(), lambda _: None, assistant=True):
                close.assert_called_once()
                worker = Thread(target=image_work, daemon=True)
                worker.start()
                assert waiting.wait(3) and not acquired.is_set()
            worker.join(3)
            assert acquired.is_set() and not worker.is_alive()
    finally:
        if dialog.winfo_exists():
            dialog.close()
        ui.active_compute = prior_compute
        ui.action = None
        ui.busy(False)


with TemporaryDirectory() as temp, patch.object(app, 'SETTINGS', Path(temp) / 'settings.json'):
    win = app.create_window()
    ui = app.Application(win)
    win.deiconify()
    win.update()
    try:
        for language in ('de','en'):
            ui.change_language(language)
            check_assistant_preloads(ui, Path(temp) / language, language)
            ui.method.set(app.translate(app.METHODS[DEFAULT_METHOD]))
            ui.choose_method()
            style = ttk.Style(win)
            role = ui.prompt_button.cget('style')
            assert style.lookup(role, 'bordercolor') == BORDER
            assert style.lookup(role, 'bordercolor', ('active',)) == GOLD
            assert style.lookup(role, 'bordercolor', ('focus',)) == GOLD_LIGHT
            assert style.lookup(role, 'bordercolor', ('focus', 'active')) == GOLD
            assert style.lookup(role, 'arrowcolor', ('disabled',)) == DISABLED
            menu = ui.prompt_menu.root
            ui.refresh_prompt_menu()
            for index in range(menu.index('end') + 1):
                if menu.type(index) == 'radiobutton':
                    assert str(menu.entrycget(index, 'selectcolor')) == app.GOLD_LIGHT
            built_in = 'Restaurieren und kolorieren 1'
            menu.invoke(app.translate(built_in))
            win.update()
            assert ui.preset.get() == app.translate(built_in)
            assert ui.prompt.get('1.0', 'end-1c') == app.PRESETS[built_in]
            ui.prompt_menu.categories[0].invoke(0)
            win.update()
            assert ui.preset.get() == app.translate('Eigener Text')
            before = ui.prompt.get('1.0', 'end-1c')
            name = 'Portrait ' * 14 + language
            with patch.object(app.messagebox, 'askstring', return_value=name):
                menu.invoke(app.translate('Prompt speichern …'))
            ui.refresh_prompt_menu()
            menu.invoke(app.translate(built_in))
            menu.invoke(name)
            win.update()
            assert ui.preset.get() == name
            for width in (win.minsize()[0], app.START_WINDOW_WIDTH):
                win.geometry(f'{width}x{win.winfo_height()}')
                win.update()
                caption = ui.preset_caption
                assert caption.cget('foreground') == app.GOLD_LIGHT
                assert caption.cget('text') == name
                assert caption.winfo_width() == ui.prompt_header.winfo_width()
                assert caption.winfo_y() >= ui.prompt_button.winfo_y() + ui.prompt_button.winfo_height()
                assert caption.winfo_rooty() + caption.winfo_height() <= ui.prompt.winfo_rooty()
                assert caption.winfo_pixels(caption.cget('wraplength')) == caption.winfo_width()
                if sys.platform == 'win32':
                    button = ui.assistant_button
                    assert button.winfo_y() + button.winfo_height() <= caption.winfo_y()
                    assert button.winfo_x() + button.winfo_width() == ui.prompt_header.winfo_width()
                long_height = caption.winfo_height()
                ui.preset.set('Test')
                win.update()
                assert long_height > caption.winfo_height()
                ui.preset.set(name)
                win.update()
            assert ui.prompt.get('1.0', 'end-1c') == before
            with patch.object(app, 'nvidia_driver_available', return_value=True):
                if sys.platform == 'win32':
                    ui.assistant_button.invoke()
                else:
                    ui.open_assistant()
            dialog = ui.assistant
            assert isinstance(dialog, PromptAssistant)
            win.update()
            assert dialog.draft.get('1.0','end-1c') == before
            assert dialog.winfo_viewable()
            assert dialog.title() == ('Prompt-Assistenz' if language == 'de' else 'Prompt assistant')
            assert dialog.message_label.cget('text') == ('Nachricht' if language == 'de' else 'Message')
            assert dialog.message_label.cget('foreground') == dialog.brief.cget('foreground')
            assert dialog.message_label.winfo_rootx() == dialog.brief.master.winfo_rootx()
            assert dialog.draft.master.winfo_rooty() < dialog.message_label.winfo_rooty() < dialog.brief.master.winfo_rooty()
            assert [w for w in dialog.winfo_children() if isinstance(w, Label) and str(w.cget('text'))] == [dialog.message_label]
            for widget, size, weight in ((dialog.message_label, 10, 'bold'), (dialog.draft, 11, 'normal'),
                                          (dialog.brief, 10, 'normal')):
                face = font.Font(root=dialog, font=widget.cget('font'))
                assert (face.cget('family'), face.cget('size'), face.cget('weight')) == ('Segoe UI', size, weight)
            if sys.platform == 'win32':
                from PIL import ImageGrab
                x, y = dialog.winfo_rootx(), dialog.winfo_rooty()
                ImageGrab.grab((x, y, x + dialog.winfo_width(), y + dialog.winfo_height())).save(
                    root.parent / f'assistant-layout-{language}.png')
            for field in (dialog.draft, dialog.brief):
                for option in ('background', 'foreground', 'insertbackground', 'selectbackground',
                               'selectforeground', 'highlightcolor', 'highlightbackground'):
                    assert field.cget(option) == ui.prompt.cget(option), option
                assert field.bind('<Button-3>') and field.bind('<Shift-F10>')
                assert field.edit_menu.menu.entrycget(0, 'label') == ('Ausschneiden' if language == 'de' else 'Cut')
            for field in (dialog.draft, dialog.brief):
                original = field.get('1.0', 'end-1c')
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
                field.delete('1.0', 'end')
                field.insert('1.0', original)
                win.update()
            send_caption = 'Senden' if language == 'de' else 'Send'
            assert dialog.send.cget('text') == send_caption
            for width,height in ((475,355),(750,520)):
                dialog.geometry(f'{width}x{height}')
                win.update()
                for model, label in [('qwen', app.translate('Qwen3.5-4B · Standard')), ('gemma', 'Gemma 4 E4B')]:
                    dialog.select_model(model)
                    check_model_caption(dialog, label)
                    check_model_menu(dialog, language)
                assert dialog.apply.winfo_rootx() >= dialog.winfo_rootx()
                right = dialog.device.winfo_rootx() + dialog.device.winfo_width()
                assert right <= dialog.winfo_rootx()+dialog.winfo_width(), (language, dialog.winfo_geometry(), right)
            file = Path(temp)/'custom.gguf'
            file.write_bytes(b'GGUF'+bytes(4)+bytes([1])+bytes(15))
            with patch('prompt_assistant.filedialog.askopenfilename', return_value=str(file)):
                dialog.model_menu.invoke('end')
            assert dialog.key == 'custom'
            assert ui.config['assistant_gguf'] == str(file.resolve())
            check_model_caption(dialog, file.name)
            check_model_menu(dialog, language)
            dialog.model_menu.invoke(app.translate('Eigene GGUF aus der Liste entfernen'))
            assert dialog.key == 'qwen' and file.exists() and not ui.config['assistant_gguf']
            check_model_menu(dialog, language)
            dialog.model_menu.invoke('Gemma 4 E4B')
            assert dialog.device.get() == ('NVIDIA (CUDA)' if language == 'de' else 'CPU')
            image_device = ui.active_compute
            prompts = []
            def fake(setup, key, custom, cuda, context, cancel, *, gpu):
                assert key == 'gemma'
                assert cuda == (len(prompts) == 0)
                prompts.append(context)
                return 'Keep the cyclist. '+context['request']
            with patch('prompt_assistant.generate', side_effect=fake), patch('prompt_assistant.download_view.confirm', return_value=True):
                for device, request in [('NVIDIA (CUDA)', 'Use soft daylight.'), ('CPU', 'Use softer shadows.')]:
                    dialog.device.set(device)
                    dialog.device.event_generate('<<ComboboxSelected>>')
                    assert ui.active_compute == image_device and app.read_settings()['assistant_device'] == device
                    dialog.brief.insert('1.0', request)
                    dialog.send.invoke()
                    assert dialog.send.cget('text') == ('Abbrechen' if language == 'de' else 'Cancel')
                    assert dialog.device.instate(['disabled'])
                    finish(ui, dialog)
                    assert dialog.send.cget('text') == send_caption
                assert prompts[1]['current_prompt'] == 'Keep the cyclist. Use soft daylight.'
                assert prompts[1]['previous_request'] == 'Use soft daylight.'
                assert ui.prompt.get('1.0','end-1c') == before
                dialog.apply.invoke()
                assert ui.prompt.get('1.0','end-1c') == 'Keep the cyclist. Use softer shadows.'
                assert ui.action is None
            with patch.object(app, 'nvidia_driver_available', return_value=False):
                ui.open_assistant()
                assert tuple(ui.assistant.device['values']) == ('CPU',)
                ui.assistant.close()
            check_running_job(ui)
            ui.method.set(app.translate(app.METHODS[UPSCALING]))
            ui.choose_method()
            assert not ui.prompt_header.winfo_ismapped()
            ui.open_assistant()
            assert not ui.assistant.winfo_exists()
    finally:
        ui.close()

# Measure the visible gaps in a fresh Tk window at each Windows display scale.
if sys.platform == 'win32':
    from PIL import ImageGrab

    for percent in (100, 150):
        with TemporaryDirectory() as temp, patch.object(app, 'SETTINGS', Path(temp) / 'settings.json'):
            win = app.create_window()
            win.tk.call('tk', 'scaling', (96 / 72) * percent / 100)
            ui = app.Application(win)
            try:
                ui.change_language('de')
                ui.method.set(app.translate(app.METHODS[DEFAULT_METHOD]))
                ui.choose_method()
                win.geometry(f'{win.minsize()[0]}x{win.minsize()[1]}+0+0')
                win.deiconify()
                win.update()
                caption = ui.preset_caption
                assert caption.cget('foreground') == app.GOLD_LIGHT
                ui.preset.set('Porträt')
                win.update()
                one_line_height = caption.winfo_height()
                ui.preset.set('Porträt restaurieren und kolorieren mit natürlicher Hautfarbe und feinen Details')
                win.update()
                assert caption.winfo_height() > one_line_height
                header_bottom = max(widget.winfo_rooty() + widget.winfo_height()
                                    for widget in (ui.prompt_button, ui.assistant_button))
                above = caption.winfo_rooty() - header_bottom
                below = ui.prompt.winfo_rooty() - (caption.winfo_rooty() + caption.winfo_height())
                gap = ui.px(app.ui.GAP_LABEL)
                assert (above, below) == (gap, gap), (percent, above, below)
                x, y = ui.prompt_header.winfo_rootx(), ui.prompt_header.winfo_rooty()
                bottom = ui.prompt.winfo_rooty() + min(35, ui.prompt.winfo_height())
                ImageGrab.grab((x, y, x + caption.winfo_width(), bottom)).save(
                    root.parent / f'prompt-spacing-{percent}.png')
                print(f'Prompt name at {percent}%: {above}px above, {below}px below', flush=True)
            finally:
                ui.close()
