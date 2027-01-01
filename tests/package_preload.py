"""Use the code and Python from the extracted portable package. No downloads."""
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk

root = Path(sys.argv[1]).resolve()
internal = root / '_internal'
sys.path.insert(0, str(internal))


def offline(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo'):
        raise AssertionError('Network access during the package test')


sys.addaudithook(offline)
import app
import preload_models
import theme
from methods import DEFAULT_METHOD
for module in (app, preload_models):
    assert Path(module.__file__).resolve().parent == internal, module
    assert Path(module.__file__).read_bytes() == (Path(__file__).resolve().parents[1] / 'src/restorenate' / Path(module.__file__).name).read_bytes()


def settle():
    for _ in range(6):
        window.update()
        time.sleep(.025)
    assert not errors, errors


def measure(widget, frame, text=False):
    x = widget.winfo_rootx() - frame.winfo_rootx()
    y = widget.winfo_rooty() - frame.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    limits = frame.winfo_width(), frame.winfo_height()
    assert widget.winfo_viewable() and min(x,y) >= 0 and min(w,h) > 1, (widget,x,y,w,h)
    assert x+w <= limits[0] and y+h <= limits[1], (widget,x,y,w,h,limits)
    if text:
        assert w >= widget.winfo_reqwidth() and h >= widget.winfo_reqheight(), (widget,w,h,widget.winfo_reqwidth(),widget.winfo_reqheight())
    return x,y,w,h


with tempfile.TemporaryDirectory() as temp:
    app.SETTINGS = Path(temp) / 'settings.json'
    app.SETTINGS.write_text('{"compute":"cpu"}')
    window = app.create_window()
    errors = []
    window.report_callback_exception = lambda typ, value, tb: errors.append(value)
    try:
        ui = app.Application(window)
        window.deiconify()
        window.attributes('-alpha', 1)
        settle()
        for language, prefix, empty in [('de','Berechnung','Keine Auswahl'), ('en','Compute','Nothing selected')]:
            ui.change_language(language)
            ui.method.set(app.translate(app.METHODS[DEFAULT_METHOD]))
            ui.choose_method()
            settle()
            ui.preset.set('Porträt restaurieren und kolorieren mit natürlicher Hautfarbe und feinen Details')
            # Reserve the longest device name even on a runner without that GPU.
            original = ui.active_compute, ui.compute.get()
            ui.active_compute = max(app.COMPUTE_DEVICES, key=lambda d: len(app.compute_label(d)))
            ui.compute.set(next(d for d in app.COMPUTE_DEVICES if d != ui.startup_compute))
            ui.update_compute_label()
            assert ui.compute_button.cget('text') == prefix + ' · ' + app.compute_label(ui.active_compute) + ' ↻'
            settle()
            minimum, height = window.minsize()
            wide = min(window.winfo_screenwidth(), minimum+320)
            print('SIZE', language,window.winfo_screenwidth(),window.winfo_screenheight(),minimum,height,wide,flush=True)
            assert wide > minimum, (wide,minimum)
            snapshots = []
            for width in (wide, minimum, wide):
                window.geometry(f'{width}x{max(height, min(860,window.winfo_screenheight()-90))}+0+0')
                settle()
                boxes = [measure(w, window, True) for w in (ui.brand_title, ui.brand_subtitle, ui.language_button,
                                                        ui.compute_button,ui.preload_button,ui.prompt_button,ui.assistant_button)]
                caption = measure(ui.preset_caption, window)
                prompt = measure(ui.prompt, window)
                assert caption[1]+caption[3] <= prompt[1], (caption,prompt)
                rows = [ui.prompt, ui.variant_row, ui.seed_row, ui.seed_actions]
                if ui.start_button.master.master is ui.settings_panel:
                    rows.append(ui.start_button)
                for above, below in zip(rows, rows[1:]):
                    assert above.winfo_ismapped() and below.winfo_ismapped()
                    gap = below.winfo_rooty() - above.winfo_rooty() - above.winfo_height()
                    assert gap >= ui.px(app.ui.GAP_LABEL), (language, width, above, below, gap)
                layout = (window.winfo_width(),window.winfo_height(),window.minsize(),ui.prompt.winfo_reqheight())
                snapshots.append((boxes,caption,prompt,layout))
                print('HEADER',language,width,layout,boxes,caption,prompt,flush=True)
                if not ui.work_limit or (not ui.compact_window and ui.work_limit[1] >= 900):
                    assert prompt[3] >= ui.prompt.winfo_reqheight(), snapshots[-1]
            assert snapshots[0] == snapshots[-1], snapshots
            ui.active_compute = original[0]
            ui.compute.set(original[1])
            ui.update_compute_label()
            for iteration in range(2):
                ui.preload_button.focus_force()
                settle()
                dialog = preload_models.PreloadDialog(window, root, app.CPU, False)
                settle()
                dialog.grab_set()
                dialog.focus_set()
                settle()
                def descendants(parent):
                    for child in parent.winfo_children():
                        yield child
                        yield from descendants(child)
                actions = [w for w in descendants(dialog) if isinstance(w,ttk.Button) and w.winfo_viewable()]
                assert len(actions) >= 2 and dialog.submit in actions
                for w in actions:
                    role = w.cget("style") or "TButton"
                    assert ttk.Style(w).layout(role)[0][0] == "Standard04.normal", role
                    assert w.bindtags().count("Standard04Keys")==1
                if sys.platform=="win32":
                    from PIL import ImageGrab
                    x,y = dialog.winfo_rootx(),dialog.winfo_rooty()
                    w,h = dialog.winfo_width(),dialog.winfo_height()
                    with ImageGrab.grab((x,y,x+w,y+h)) as shot:
                        for xx in (0,w-3):
                            for yy in (0,h-3):
                                assert max(hi for lo,hi in shot.crop((xx,yy,xx+3,yy+3)).convert("RGB").getextrema()) < 128
                label, = [w for w in dialog.submit.master.master.winfo_children()
                          if isinstance(w,tk.Label) and str(w.cget('textvariable')) == str(dialog.total)]
                checks = [w for w in descendants(dialog) if isinstance(w, theme.ctk.CTkCheckBox)]
                assert len(checks) >= 2
                def check_boxes():
                    result = []
                    for box in checks:
                        assert box.cget("corner_radius") == 2
                        assert box.cget("checkbox_width") == box.cget("checkbox_height") == 24
                        canvas = box._canvas
                        if canvas.winfo_ismapped():
                            w, h = canvas.winfo_width(), canvas.winfo_height()
                            assert w == h and abs(w - box._apply_widget_scaling(24)) <= 1
                        result.append((box.winfo_geometry(), canvas.winfo_geometry()))
                    return result
                initial = check_boxes()
                for checked in [False, True, False]:
                    dialog.select_all(checked)
                    settle()
                    assert check_boxes() == initial
                    count = len(dialog.selection())
                    expected = prefix + ': CPU'
                    assert count >= 2 if checked else count == 0
                    if checked:
                        assert dialog.quoted_downloads
                    else:
                        expected += ' · ' + empty
                    assert dialog.total.get() == expected, (expected,dialog.total.get())
                    assert dialog.submit.instate(['disabled']) == (not checked)
                    print('PRELOAD', language, iteration, count, expected, measure(label,dialog,True),
                          measure(dialog.submit,dialog,True), flush=True)
                dialog.event_generate('<Escape>')
                settle()
                assert not dialog.winfo_exists() and not window.grab_current()
                print('FOCUS', language,window.focus_get(),flush=True)
                assert window.focus_get() == ui.preload_button
    finally:
        window.destroy()
