"""Check the packaged Windows UI and model default with a local test image."""
import ctypes
from ctypes import wintypes
from pathlib import Path
from queue import Queue
import sys
from threading import Event, Thread
from time import monotonic, sleep
from unittest.mock import patch
import tkinter as tk
from tkinter import font, ttk

from PIL import Image, ImageChops, ImageGrab


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / '_internal'))

import app
from methods import (CLEARREALITY, DDCOLOR_TINY, LANCZOS, NOMOS2_HQ, ULTRASHARP_LITE, UPSCALE_MENU_SECTIONS,
                     UPSCALING, VOSR2, resolve_upscaler)
from model_hints import DESCRIPTIONS
from field_focus import check_field_focus, field_focus_maps
from output_destination import check_output_destination
from reference_controls import check_reference_controls
from sizes import FULL_HD


def capture_popup(menu, destination, headings=(), *, hover_index=None, hint_seen=None):
    user32 = ctypes.windll.user32
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    result = Queue()
    heading_centers = [(menu.yposition(index) + menu.yposition(index + 1)) // 2 for index in headings]
    hover_y = (menu.yposition(hover_index) + menu.yposition(hover_index + 1)) // 2 if hover_index is not None else None
    user32.SetCursorPos(0, 0)

    def capture():
        try:
            deadline = monotonic() + 4
            while monotonic() < deadline:
                popup = user32.FindWindowW('#32768', None)
                if popup and user32.IsWindowVisible(popup):
                    sleep(0.25)  # Let Windows finish animating the native popup.
                    bounds = wintypes.RECT()
                    if user32.GetWindowRect(popup, ctypes.byref(bounds)):
                        box = bounds.left, bounds.top, bounds.right, bounds.bottom
                        with ImageGrab.grab(box) as screenshot:
                            screenshot.save(destination)
                            for y in heading_centers:
                                user32.SetCursorPos(bounds.left + screenshot.width // 2, bounds.top + y)
                                sleep(0.15)
                                with ImageGrab.grab(box) as hovered:
                                    assert not ImageChops.difference(screenshot, hovered).getbbox(), (destination, y)
                            if hover_y is not None:
                                user32.SetCursorPos(bounds.left + screenshot.width // 2, bounds.top + hover_y)
                                assert hint_seen.wait(3), 'No description appeared for the highlighted model'
                            result.put(screenshot.width)
                            return
                sleep(0.03)
            result.put(AssertionError('Native menu did not appear'))
        except Exception as error:
            result.put(error)
        finally:
            user32.keybd_event(0x1B, 0, 0, 0)  # Escape closes TrackPopupMenu.
            user32.keybd_event(0x1B, 0, 2, 0)

    Thread(target=capture, daemon=True).start()
    menu.post(32, 32)
    width = result.get(timeout=10)
    if isinstance(width, Exception):
        raise width
    return width


def check_downloads_dialog(gui, language):
    from methods import SEEDVR7
    setup = app.Setup(method=UPSCALING, upscaler=SEEDVR7, compute=app.NVIDIA)
    transfers = {spec['path']: spec['size'] for spec in setup.models}
    def inspect(dialog):
        dialog.deiconify()
        dialog.update()
        assert SEEDVR7 in dialog.summary.get('1.0', 'end')
        assert not dialog.details.winfo_ismapped()
        for state in ('summary', 'details'):
            dialog.update()
            assert dialog.accept.winfo_ismapped() and dialog.cancel.winfo_ismapped()
            assert dialog.accept.winfo_rootx() >= dialog.cancel.winfo_rootx()+dialog.cancel.winfo_width()
            x,y = dialog.winfo_rootx(), dialog.winfo_rooty()
            sleep(.12)
            with ImageGrab.grab((x,y,x+dialog.winfo_width(),y+dialog.winfo_height())) as shot:
                shot.save(root.parent / f'download-{state}-{language}.png')
            dialog.toggle.invoke()
            dialog.update()
            assert dialog.details.winfo_ismapped() == (state == 'summary')
        for path in transfers:
            assert Path(path).name in dialog.details.get('1.0', 'end')
            assert Path(path).name not in dialog.summary.get('1.0', 'end')
        dialog.cancel.invoke()
        return dialog.accepted

    with patch.object(app.DownloadDialog, 'show', inspect):
        assert not gui.approve_setup(setup, SEEDVR7, transfers, False)


def check_native_menus(gui):
    window = gui.window
    controls = gui.look_controls
    controls.check.toggle()
    for language in ('de', 'en'):
        gui.change_language(language)
        window.update()
        check_downloads_dialog(gui, language)
        window.focus_force()
        method_menu = gui.method_menu
        headings = [method_menu.index(app.translate(heading)) for heading in ('Bearbeiten', 'Kolorieren')]
        capture_popup(method_menu, root.parent / f'model-menu-{language}.png', headings)
        upscale_menu = gui.upscale_menu
        assert all(key in DESCRIPTIONS for key in upscale_menu.choices)
        hints = gui.upscale_hints
        shown = Event()
        original_show = hints.show

        def observe_hint():
            original_show()
            label, = hints.window.winfo_children()
            if hints.key == NOMOS2_HQ and label.cget('text') == DESCRIPTIONS[NOMOS2_HQ][int(language == 'en')]:
                shown.set()

        hints.show = observe_hint
        headings = [upscale_menu.index(app.translate(heading)) for heading, _ in UPSCALE_MENU_SECTIONS]
        try:
            capture_popup(upscale_menu, root.parent / f'upscaler-menu-{language}.png', headings,
                          hover_index=upscale_menu.choices[NOMOS2_HQ][1], hint_seen=shown)
        finally:
            hints.show = original_show
            hints.hide()
        for name, menu in (('model-submenu', method_menu), ('lut-menu', controls.menu)):
            group_font = font.Font(window, font=menu.cget('font'))
            choices = [(group_font.measure(group.entrycget(index, 'label')), group, index)
                       for group, index in menu.choices.values() if group is not menu]
            text_width, group, index = max(choices, key=lambda option: option[0])
            group.invoke(index)
            width = capture_popup(group, root.parent / f'{name}-{language}.png')
            assert width >= text_width + 14, (language, name, width, text_width, group.entrycget(index, 'label'))
            print(f'{language} {name} has {width}px for a {text_width}px label and its checkmark.')
        gui.load_processing_preset('Standard')
        menu = gui.processing_menu
        window.update()
        destination = root.parent / f'preset-menu-{language}.png'
        width = capture_popup(menu, destination)
        preset_font = font.Font(window, font=menu.cget('font'))
        label_width = max(preset_font.measure(menu.entrycget(index, 'label')) for _, index in menu.choices.values())
        assert width >= label_width + 14
        with Image.open(destination) as screenshot:
            assert any(r >= 175 and 115 <= g < r and b < g - 25 for r, g, b in screenshot.convert('RGB').getdata())


def check_stop_after_result(gui):
    gui.action = 'run'
    gui.busy(True)
    try:
        # Process the real queue without registering a second periodic poll.
        with patch.object(gui.window, 'after'):
            gui.events.put(('begin', None))
            gui.poll()
            assert gui.stop_button.instate(['disabled'])
            for more_results in (False, True, False):
                assert gui.begin_result(more_results)
                gui.events.put(('image_started', monotonic()))
                gui.poll()
                assert gui.stop_button.instate(['!disabled' if more_results else 'disabled'])
                assert gui.start_button.instate(['!disabled'])
            gui.stop()  # A late click during the final result must be harmless.
            assert not gui.stop_after.is_set()
            assert gui.begin_result(True)
            gui.stop()
            assert gui.stop_after.is_set() and not gui.begin_result(False)
    finally:
        gui.more_results = False
        gui.stop_after.clear()
        gui.image_started = None
        gui.action = None
        gui.busy(False)


def check_closed_upscaler(gui):
    window, button = gui.window, gui.upscale_options
    previous_size, previous_upscaler = gui.size.get(), gui.upscaler.get()
    gui.size.set(app.translate(FULL_HD))
    gui.upscaler.set(NOMOS2_HQ)
    gui.update_size_controls()
    window.update()
    left, top = button.winfo_rootx(), button.winfo_rooty()
    box = (left, top, left + button.winfo_width(), top + button.winfo_height())
    with ImageGrab.grab(box) as labelled:
        button.configure(textvariable='', text='')
        window.update()
        with ImageGrab.grab(box) as blank:
            bounds = ImageChops.difference(labelled, blank).getbbox()
        labelled.save(root.parent / 'upscaler-field.png')
    gui.size.set(previous_size)
    gui.upscaler.set(previous_upscaler)
    gui.update_size_controls()
    style_font = ttk.Style(window).lookup(button.cget('style'), 'font') or 'TkDefaultFont'
    text_width = font.Font(window, font=style_font).measure(NOMOS2_HQ)
    assert bounds and bounds[2] - bounds[0] >= text_width - 6, (bounds, text_width)


assert resolve_upscaler(UPSCALING) == NOMOS2_HQ
assert resolve_upscaler(UPSCALING, ULTRASHARP_LITE) == ULTRASHARP_LITE
assert resolve_upscaler(DDCOLOR_TINY) == LANCZOS
assert app.BUILTIN_PROCESSING_PRESETS['Standard']['upscaler'] == CLEARREALITY
assert app.BUILTIN_PROCESSING_PRESETS['Detailrekonstruktion']['upscaler'] == VOSR2

image_path = root.parent / 'reference.png'
with Image.new('RGB', (48, 32), '#303030') as image:
    image.save(image_path)

window = tk.Tk()
try:
    ttk.Style(window).theme_use('clam')
    native_focus = field_focus_maps(window)
    gui = app.Application(window)
    window.geometry('950x720')
    gui.pick_sources(image_path)
    check_reference_controls(gui, image_path)
    gui.set_second_image(image_path)
    window.lift()
    window.update()
    gui.update_window_minimum()
    row = gui.second_row
    left, top = row.winfo_rootx(), row.winfo_rooty()
    with ImageGrab.grab((left, top, left + row.winfo_width(), top + row.winfo_height())) as screenshot:
        screenshot.save(root.parent / 'reference-controls.png')
    popup = str(window.tk.call('ttk::combobox::PopdownWindow', str(gui.size_widget)))
    assert window.tk.call(popup + '.f.sb', 'cget', '-style') == ''
    style = ttk.Style(window)
    assert style.lookup('Vertical.TScrollbar', 'background') == app.BORDER
    assert style.lookup('Vertical.TScrollbar', 'troughcolor') == app.SECONDARY_BG
    assert style.lookup('Vertical.TScrollbar', 'arrowcolor') == app.MUTED
    assert style.lookup('Vertical.TScrollbar', 'background', ('active',)) == app.HOVER_BG
    check_field_focus(gui, native_focus)
    check_stop_after_result(gui)
    check_closed_upscaler(gui)
    check_native_menus(gui)
finally:
    window.destroy()

print('Windows model default, field focus, reference controls and dropdown styles passed.')

check_output_destination()
