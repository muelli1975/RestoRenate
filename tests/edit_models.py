"""Check the new model plans, edit graphs, and the packaged controls."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import font, ttk
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / '_internal' if (root / '_internal').is_dir() else root))

from export_metadata import editable_workflow, seed_from_metadata
from methods import (CLEARREALITY, PUREPHOTO, DDCOLOR_TINY, FIBO2_TURBO, FLUX2, FLUX3, LANCZOS, METHODS, MICROSOFT, NOMOS2_HQ,
                     NICKELBACK, SUPERSCALE_8, SUPERSCALE_SP, REALESRGAN_X4, UPSCALE_SCALES,
                     MULTIJPG, NOMOS8K_DAT, SEEDVR2, SEEDVR7, KANDINSKY, UPSCALE_MENU_SECTIONS, UPSCALERS, UPSCALING,
                     VOSR2, available_methods, model_files)
from portable_setup import CPU, MACOS, MPS, NVIDIA, Setup
from restoration import report_progress, restore, restoration_graph
from sizes import CUSTOM_SIZE, DOUBLE_SIZE, FULL_HD, NO_RESCALE, QHD, UHD_8K, ULTRA_HD
from theme import GOLD_LIGHT


class TestWindow(tk.Tk):
    """Close each test interpreter cleanly, including application-initiated exits."""

    def destroy(self):
        for token in self.tk.splitlist(self.tk.call("after", "info")):
            self.tk.call("after", "cancel", token)
        super().destroy()


def has_choice_mark(menu, choice_menu, index):
    if menu.windowing_system == 'win32':
        assert int(choice_menu.entrycget(index, 'indicatoron')) == 1
        assert int(choice_menu.entrycget(index, 'hidemargin')) == 0
        assert choice_menu.entrycget(index, 'image') == ''
        return choice_menu.getvar(choice_menu.entrycget(index, 'variable')) == choice_menu.entrycget(index, 'value')
    return choice_menu.entrycget(index, 'image') == str(menu.check)


def make_graph(second=None):
    models = {key: filename for key, (_, _, filename) in model_files(FLUX3, LANCZOS).items()}
    return restoration_graph(FLUX3, models, 'main.png', (1024, 768), (0, 2, 1024, 764),
                             'Remove the scratch.', 123456789, False, False, second_image=second)


def check_graphs():
    assert FLUX3 in available_methods(False)
    assert FLUX3 not in available_methods(False, cpu=True)
    flux, single = make_graph('reference.png'), make_graph()
    assert flux['6']['inputs']['images.image2'] == flux['8']['inputs']['images.image1'] == ['30', 0]
    assert '30' not in single and 'images.image2' not in single['6']['inputs']
    assert flux['9']['inputs']['steps'] == 16
    for graph in (flux, single):
        assert graph['11']['inputs']['height'] == 764
        assert seed_from_metadata({'prompt': json.dumps(graph)}) == 123456789
    flux_files, fibo_files = (
        {Path(spec['path']).name: spec for spec in Setup(root, method=method, upscaler=LANCZOS).models}
        for method in (FLUX3, FIBO2_TURBO)
    )
    for name in ('qwen3vl_4b_int8_convrot.safetensors', 'flux2-vae.safetensors'):
        assert flux_files[name] == fibo_files[name]
    new_flux = flux_files.keys() - fibo_files.keys()
    assert len(new_flux) == 2
    assert all(flux_files[name]['repo'] == 'KoalaNation/FLUX-3-KLEIN-MODELS' for name in new_flux)


def check_backend_schemas(definitions):
    graph = make_graph('reference.png')
    for node in graph.values():
        definition = definitions[node['class_type']]
        inputs = node['inputs']
        fields = {}
        for group in definition['input'].values():
            for name, spec in group.items():
                fields[name] = spec
                if spec[0] == 'COMFY_DYNAMICCOMBO_V3' and name in inputs:
                    option = next(option for option in spec[1]['options'] if option['key'] == inputs[name])
                    for children in option['inputs'].values():
                        fields.update((f'{name}.{child}', info) for child, info in children.items())
                if spec[0] == 'COMFY_AUTOGROW_V3':
                    template = spec[1]['template']
                    names = template.get('names')
                    if names is None:
                        names = [f"{template['prefix']}{index}" for index in range(template['max'])]
                    item, = (item for group in template['input'].values() for item in group.values())
                    fields.update((f'{name}.{child}', item) for child in names)
        assert set(inputs) <= fields.keys(), (node['class_type'], set(inputs) - fields.keys())
        if node['class_type'] == 'CLIPLoader':
            spec = fields['type']
            choices = spec[1]['options'] if spec[0] == 'COMBO' else spec[0]
            assert inputs['type'] in choices

    workflow = editable_workflow(graph, definitions, 'main.png', second_image='reference.png')
    for node in workflow['nodes']:
        if node['type'] == 'TextGenerateV2':
            assert 'on' in node['widgets_values'] and 123456789 in node['widgets_values']
            assert {'images.image1', 'images.image2', 'system_prompt'} <= {slot['name'] for slot in node['inputs']}
    print('The FLUX 3 API graph matches the installed ComfyUI node schemas.')


def check_upscale_graphs(source, directory):
    expected = (333, 200)
    choices = {
        **dict.fromkeys((NICKELBACK, SUPERSCALE_8, SUPERSCALE_SP, REALESRGAN_X4), ('ImageUpscaleWithModel', 13, 1)),
        MULTIJPG: ('ImageUpscaleWithModel', 13, 1),
        NOMOS8K_DAT: ('ImageUpscaleWithModel', 13, 1),
        SEEDVR2: ('SeedVR2PostProcessing', 48, 2),
        SEEDVR7: ('SeedVR2PostProcessing', 48, 2),
        KANDINSKY: ('RestoRenateKandinskySR', 40, 11),
        VOSR2: ('VOSR2Upscale', 41, 5),
    }
    for upscaler, (node_type, node_id, files) in choices.items():
        setup = Setup(root, method=UPSCALING, upscaler=upscaler)
        if upscaler==KANDINSKY:
            combined = Setup(root, method=MICROSOFT, upscaler=KANDINSKY, compute=NVIDIA)
            assert not any(item['path'] in combined.sr_wheels for item in combined.microsoft_wheels)
            assert len(combined.sr_wheels)==6
            assert (root / 'vendor/RestoRenateSR/__init__.py').is_file()
        assert len(setup.models) == files and all(len(spec['sha256']) == 64 for spec in setup.models)
        for method in (UPSCALING, MICROSOFT):
            models = {key: file for key, (_, _, file) in model_files(method, upscaler).items()}
            client = SimpleNamespace(root=directory, image=lambda _: Image.new('RGB', expected))
            record = dict(method=method, models=models, prompt='', seed=None)
            with patch('restoration.generate', return_value={'filename': 'out.png'}) as run:
                output, warning = restore(client, models, source, directory, 'PNG', None, '', None,
                                          lambda _: None, lambda: False, record, method=method,
                                          size_choice=(CUSTOM_SIZE, expected[0]), upscaler=upscaler)
            graph = run.call_args.args[1]
            assert graph[str(node_id)]['class_type'] == node_type
            if upscaler in (NICKELBACK, SUPERSCALE_8, SUPERSCALE_SP, REALESRGAN_X4):
                key, = model_files(UPSCALING, upscaler)
                loader_id, _ = graph[str(node_id)]['inputs']['upscale_model']
                assert graph[loader_id]['inputs']['model_name'] == Path(setup.models[0]['path']).name
                assert UPSCALE_SCALES[key] == (8 if upscaler == SUPERSCALE_8 else 4)
            if upscaler in (SEEDVR2, SEEDVR7):
                tiles = dict(tile_size=512, overlap=128, temporal_size=4096, temporal_overlap=8)
                assert graph['44'] == {'class_type': 'VAEEncodeTiled', 'inputs': {'pixels': ['41', 0], 'vae': ['42', 0], **tiles}}
                assert graph['47'] == {'class_type': 'VAEDecodeTiled', 'inputs': {'samples': ['46', 0], 'vae': ['42', 0], **tiles}}
                assert graph['46']['inputs']['latent_image'] == ['44', 0]
                assert graph['48']['inputs']['images'] == ['47', 0]
                assert graph['43']['inputs']['unet_name'].endswith(('7b' if upscaler == SEEDVR7 else '3b') + '_int8_convrot.safetensors')
            if upscaler == KANDINSKY:
                assert graph['40']['inputs']['creativity'] == 4
                assert graph['40']['inputs']['factor'] in (2,4)
            assert graph['80']['inputs']['image'] == [str(node_id), 0]
            assert graph['80']['inputs']['width'] == expected[0]
            assert graph['80']['inputs']['height'] == expected[1]
            first_id = '40' if upscaler in (SEEDVR2, SEEDVR7) else str(node_id)
            assert graph[first_id]['inputs']['image'] == (['4', 0] if method == UPSCALING else ['11', 0])
            assert not warning
            with Image.open(output) as result:
                assert result.size == expected and 'workflow' in result.info
                assert str(node_id) in json.loads(result.info['prompt'])
            assert set(models) <= record['settings']['models'].keys()
    print(f'{len(choices)} upscale models passed both export paths and model-manifest checks.')


def check_alignment(directory):
    import numpy as np
    from crop import Alignment, CropRegion, box_size, fit_aspect, resize_box
    from crop_dialog import CropDialog
    from imaging import align_photo, open_photo
    from language import translate

    for size in ((2, 50), (63, 97), (25, 1)):
        solid = Image.new('RGB', size, 'white')
        alignment = Alignment(-5, -20)
        fitted = alignment.fit_box(size, (0, 0, *size))
        assert align_photo(solid, alignment, fitted).getextrema()[0] == (255, 255)
    first, second = (directory / name for name in ('lines.png', 'other.png'))
    y, x = np.indices((120, 240))
    lines = np.where((x % 20 < 3) | (y % 20 < 3), 80, 230).astype('uint8')
    image = Image.fromarray(lines).convert('RGB')
    image.save(first)
    image.save(second)
    window = TestWindow()
    try:
        dialog = CropDialog(window, (first, second), {}, first)
        window.update()
        for control in (dialog.angle_slider, dialog.vertical_slider, dialog.side_slider):
            field = control.entry
            assert field.cget("corner_radius") == 0
            assert (field.cget("width"), field.cget("height")) == (60, 25)
            inset = int(field._entry.grid_info()["padx"])
            assert abs(inset - field._apply_widget_scaling(8)) <= 1
        assert tuple(dialog.aspect_choice['values'][:2]) == ('Original', translate('Frei'))
        assert dialog.aspect_choice.get() == 'Original' and dialog.aspect == 'original'
        dialog.box = resize_box(dialog.box, image.size, (1, 1), (120, 60), dialog.aspect)
        assert box_size(dialog.box) == (120, 60)
        dialog.load_source(1)
        dialog.load_source(0)
        assert dialog.aspect_choice.get() == 'Original' and box_size(dialog.box) == (120, 60)
        turned = dialog.crops[first].rotated(1)
        assert turned.aspect == 'original' and turned.size == (60, 120)
        for size in ((1009, 701), (701, 1009)):
            box = fit_aspect((2, 8, 60, 70), size, 'original')
            w, h = box_size(box)
            assert 1 < min(w, h) <= max(w, h) < 100
            assert abs(w * size[1] - h * size[0]) <= max(size)
        dialog.aspect_choice.set(translate('Frei'))
        dialog.choose_aspect(None)
        dialog.box = (8, 16, 52, 87)
        dialog.load_source(1)
        dialog.load_source(0)
        assert dialog.aspect is None and dialog.box == (8, 16, 52, 87)
        dialog.reset_crop()
        assert dialog.aspect_choice.get() == 'Original' and dialog.aspect == 'original'
        dialog.canvas.focus_force()
        window.update()
        def press(sequence):
            dialog.canvas.event_generate(sequence)
            window.update()
        dialog.box = (40, 20, 200, 100)
        for step, expected in (('Right', (41, 20, 201, 100)), ('Left', (40, 20, 200, 100))):
            press(f'<{step}>')
            assert dialog.box == expected and dialog.alignment == Alignment()
        press('<Control-Down>')
        assert dialog.box == (40, 25, 200, 105)
        press('<Control-Up>')
        assert dialog.box == (40, 20, 200, 100)
        for key, value in (('Shift-Right', 0.1), ('Shift-Left', 0)):
            press(f'<{key}>')
            assert dialog.angle.get() == value and dialog.box == (40, 20, 200, 100)
            grid_lines = [item for item in dialog.canvas.find_withtag('selection') if dialog.canvas.type(item) == 'line']
            # Two strokes per guide, in both directions.
            assert len(grid_lines) == (32 if value else 8)
        from theme import BORDER, GOLD, GOLD_LIGHT

        horizon = dialog.angle_slider
        perspective = dialog.vertical_slider
        def center_y(widget):
            return widget.winfo_rooty() + widget.winfo_height() / 2

        for controls in ((horizon, perspective), (horizon, perspective, dialog.side_slider)):
            dialog.side_slider.set_visible(dialog.side_slider in controls)
            window.update_idletasks()
            for control in controls:
                assert control.slider.winfo_ismapped()
                for widget in (control.slider, control.entry):
                    assert abs(center_y(widget) - center_y(dialog.fit_button)) <= 1
        dialog.set_sliders()
        assert horizon.caption.cget('text') == translate('Horizont')
        assert perspective.caption.cget('text') == translate('Perspektive')
        assert horizon.slider.cget('fg_color') == BORDER
        assert horizon.slider.cget('button_color') == GOLD_LIGHT
        horizon.value.set('-2,4')
        horizon.commit()
        window.update()
        assert dialog.angle.get() == -2.4 and dialog.alignment.angle == 2.4
        assert horizon.value.get() == '-2' + translate(',') + '4°'
        rail = horizon.slider._canvas
        segment = tk.Canvas.coords(rail, 'centered_progress')
        assert rail.itemcget('centered_progress', 'fill') == GOLD
        perspective.set_value(3)
        for state in (0, 4):
            if window.tk.call('tk', 'windowingsystem') == 'x11':
                rail.event_generate('<Button-4>', state=state)
            else:
                rail.event_generate('<MouseWheel>', delta=120, state=state)
            assert dialog.angle.get() == -2.4
        if window.tk.call('tk', 'windowingsystem') == 'x11':
            rail.event_generate('<Button-4>', state=1)
        else:
            rail.event_generate('<MouseWheel>', delta=120, state=1)
        window.update()
        assert dialog.angle.get() == -2.3
        horizon.set_value(2.4)
        window.update()
        assert tk.Canvas.coords(rail, 'centered_progress')[0] == segment[2]
        for time in (1000, 1150):
            rail.event_generate('<ButtonPress-1>', x=10, y=8, time=time)
            rail.event_generate('<ButtonRelease-1>', x=10, y=8, time=time + 10)
        window.update()
        assert dialog.angle.get() == 0 and dialog.vertical.get() == 3
        assert rail.itemcget('centered_progress', 'state') == 'hidden'
        perspective.set_value(0)
        band = Image.new('L', (200, 120))
        band.paste(255, (55, 0, 145, 120))
        for key, value in (('Shift-Up', 20), ('Shift-Down', -20)):
            dialog.vertical.set(0)
            for _ in range(21):
                dialog.canvas.event_generate(f'<{key}>')
            window.update()
            assert dialog.vertical.get() == value
            frame = np.asarray(align_photo(band, dialog.alignment))
            top = (frame[15] > 127).sum()
            bottom = (frame[-16] > 127).sum()
            assert top > bottom if value > 0 else bottom > top
        dialog.reset_crop()
        dialog.angle.set(2.4)
        dialog.vertical.set(-16)
        dialog.change_alignment()
        window.update()
        assert dialog.alignment == Alignment(-2.4, 16)
        fitted = dialog.box
        w, h = box_size(fitted)
        assert w < image.width and abs(w * image.height - h * image.width) <= max(image.size) / 2
        dialog.fit_edges()
        assert dialog.box == fitted
        dialog.angle.set(0)
        dialog.vertical.set(0)
        dialog.change_alignment()
        assert dialog.box == (0, 0, *image.size)
        dialog.angle.set(2.4)
        dialog.vertical.set(-16)
        dialog.change_alignment()
        window.update()
        assert dialog.box == fitted
        assert dialog.display.tobytes() == align_photo(dialog.preview_base, dialog.alignment).tobytes()
        dialog.load_source(1)
        assert dialog.alignment == Alignment()
        dialog.load_source(0)
        assert dialog.alignment == Alignment(-2.4, 16)
        dialog.apply_crop()
        crop = dialog.result[1][first]
        assert second not in dialog.result[1] and crop.size[0] < image.width
        dialog = CropDialog(window, (first,), {first: crop}, first)
        dialog.reset_crop()
        dialog.destroy()
        assert dialog.result is None
    finally:
        window.destroy()
    pixels, _ = open_photo(first, crop=crop)
    assert pixels.tobytes() == align_photo(image, crop.alignment).crop(crop.box).tobytes()
    assert pixels.getextrema()[0][0] > 0
    rotated, _ = open_photo(first, rotation=1, crop=crop.rotated(1))
    assert rotated.tobytes() == pixels.transpose(Image.Transpose.ROTATE_270).tobytes()
    models = {}
    record = dict(method=UPSCALING, models=models, prompt='', seed=None)
    output, _ = restore(None, models, first, directory, 'PNG', None, '', None, lambda _: None,
                        lambda: False, record, method=UPSCALING, size_choice=(CUSTOM_SIZE, max(pixels.size)),
                        upscaler=LANCZOS, source_crop=crop)
    with Image.open(output) as saved:
        assert saved.size == pixels.size and saved.convert('RGB').tobytes() == pixels.tobytes()
    assert CropRegion.from_record(record) == crop
    assert record['settings']['source_alignment'] == record['source_alignment']


def check_vosr_progress():
    graph = {'41': {'class_type': 'VOSR2Upscale'}, '80': {'class_type': 'ImageScale'}}
    statuses, percentages = [], []

    def report(kind, **data):
        report_progress({'type': kind, 'data': {'prompt_id': 'current', 'node': '41', **data}},
                        graph, 'current', statuses.append, percentages.append)

    with patch('language._current_language', 'de'):
        report('progress', value=2, max=2)
        report('restorenate_vosr_phase', prompt_id='previous', phase='color_alignment')
        report('restorenate_vosr_phase', node='80', phase='color_alignment')
        report('restorenate_vosr_phase', phase='decode')
        report('restorenate_vosr_phase', phase='color_alignment')
        report('executing', node='80')
    assert statuses == ['Bild wird skaliert · Kachel 2 von 2', 'Bild wird dekodiert …',
                        'Farben werden angeglichen …', 'Ausgabegröße wird angepasst …']
    assert percentages == [100, None, None, None]
    graph['7'] = {'class_type': 'KSampler'}
    with patch('language._current_language', 'en'):
        report('progress', value=1, max=2)
        report('progress', node='7', value=2, max=8)
    assert statuses[-2:] == ['Resizing image · tile 1 of 2', 'Processing image · step 2 of 8']


def check_layout(source, language):
    import app
    from preload_models import PreloadDialog

    def menu_labels(menu):
        return [menu.entrycget(index, 'label') for index in range(menu.index('end') + 1)
                if menu.type(index) != 'separator']

    window = TestWindow()
    gui = None
    compute = MPS if MACOS else NVIDIA
    try:
        ttk.Style(window).theme_use('clam')
        with patch.object(app, 'read_settings', return_value={'language': language, 'compute': compute}):
            gui = app.Application(window)
        with patch.object(gui, 'save_settings'):
            gui.pick_sources(source)
            assert gui.processing_menu.entrycget(0, 'label') == app.translate('Standard')
            assert gui.processing_menu.entrycget(1, 'label') == app.translate('Detailrekonstruktion')
            menu = gui.method_menu
            headings = ('Bearbeiten', 'Kolorieren', 'Nur skalieren') if language == 'de' else ('Edit', 'Colorize', 'Resize only')
            assert menu_labels(menu) == [headings[0], METHODS[FIBO2_TURBO], 'FireRed', 'FLUX', METHODS[MICROSOFT],
                                         'Qwen', headings[1], 'DDColor', 'DeOldify', headings[2]]
            assert menu.entrycget(headings[0], 'state') == menu.entrycget(headings[1], 'state') == 'disabled'
            assert all(str(menu.entrycget(heading, 'activebackground')) == str(menu.cget('background'))
                       for heading in headings[:2])
            if menu.windowing_system != 'aqua':
                assert str(menu.cget('disabledforeground')) == GOLD_LIGHT
            graphic = 'image' if menu.windowing_system == 'aqua' else 'bitmap'
            for heading in headings[:2]:
                assert menu.entrycget(heading, graphic) and menu.entrycget(heading, 'compound') == 'none'
            assert menu.entrycget(headings[2], 'value') == app.translate(METHODS[UPSCALING])
            upscale_menu = gui.upscale_menu
            assert tuple(heading for heading, _ in UPSCALE_MENU_SECTIONS) == (
                'ESRGAN', 'DAT', 'MoSR', 'RealPLKSR', 'SPAN', 'SwinIR', 'Generative Upscaler',
            )
            assert dict(UPSCALE_MENU_SECTIONS)['SPAN'] == (CLEARREALITY, MULTIJPG, PUREPHOTO)
            assert UPSCALE_MENU_SECTIONS[-1][1] == (KANDINSKY, SEEDVR2, SEEDVR7, VOSR2)
            assert len(UPSCALERS) == len(set(UPSCALERS))
            assert menu_labels(upscale_menu) == [LANCZOS] + [
                value for heading, choices in UPSCALE_MENU_SECTIONS
                for value in (app.translate(heading), *choices) if value != KANDINSKY or compute==NVIDIA
            ]
            assert tuple(upscale_menu.choices) == tuple(key for key in UPSCALERS if key != KANDINSKY or compute==NVIDIA)
            assert all(upscale_menu.entrycget(app.translate(heading), 'state') == 'disabled'
                       for heading, _ in UPSCALE_MENU_SECTIONS)
            upscale_menu.invoke(MULTIJPG)
            assert gui.upscaler.get() == MULTIJPG and has_choice_mark(upscale_menu, upscale_menu, MULTIJPG)
            flux = menu.nametowidget(menu.entrycget('FLUX', 'menu'))
            assert [flux.entrycget(index, 'value') for index in range(flux.index('end') + 1)] == [METHODS[FLUX2], METHODS[FLUX3]]
            assert menu.entrycget('FLUX', 'image') == str(menu.blank)
            flux.invoke(1)
            assert gui.current_method == FLUX3
            assert menu.entrycget('FLUX', 'image') == str(menu.check) and has_choice_mark(menu, flux, 1)
            assert not has_choice_mark(menu, flux, 0)
            assert not has_choice_mark(menu, menu, METHODS[FIBO2_TURBO])
            window.update()
            assert gui.second_row.winfo_ismapped()
            minimum = window.minsize()
            for width, height in ((app.START_WINDOW_WIDTH, app.START_WINDOW_HEIGHT), minimum):
                window.geometry(f'{width}x{height}')
                window.update()
                button = gui.method_widget
                chosen_font = ttk.Style(window).lookup(button.cget('style'), 'font') or 'TkDefaultFont'
                text_width = font.Font(window, font=chosen_font).measure(METHODS[FLUX3])
                assert button.winfo_width() >= text_width + 28, (button.winfo_width(), text_width)
                assert gui.footer.winfo_ismapped() and button.winfo_ismapped()
                upscale_button = gui.upscale_options
                assert int(upscale_button.cget('width') or 0) == 0
                upscale_font = ttk.Style(window).lookup(upscale_button.cget('style'), 'font') or 'TkDefaultFont'
                upscale_width = max(font.Font(window, font=upscale_font).measure(name) for name in UPSCALERS)
                assert upscale_button.winfo_width() >= upscale_width + 20, (upscale_button.winfo_width(), upscale_width)
                size_field = gui.size_widget
                size_font = ttk.Style(window).lookup('TCombobox', 'font') or 'TkDefaultFont'
                size_width = max(font.Font(window, font=size_font).measure(name) for name in size_field.cget('values'))
                assert size_field.winfo_width() >= size_width + 20, (size_field.winfo_width(), size_width)
                print(f'{language} {FLUX3}: {window.winfo_width()}x{window.winfo_height()}, '
                      f'minimum {minimum}, method field {button.winfo_width()}x{button.winfo_height()} px, '
                      f'upscaler field {upscale_button.winfo_width()}x{upscale_button.winfo_height()} px, '
                      f'target size field {size_field.winfo_width()}x{size_field.winfo_height()} px.')
            original_height = gui.size_widget.winfo_height()
            menu.invoke(headings[2])
            window.update()
            assert gui.scale_button.winfo_ismapped()
            for dimensions in (minimum, (app.START_WINDOW_WIDTH, app.START_WINDOW_HEIGHT)):
                window.geometry('%dx%d' % dimensions)
                for name in app.size_choices(UPSCALING):
                    gui.size.set(app.translate(name))
                    window.update()
                    field = gui.scale_button
                    assert field.winfo_height() == original_height == gui.format_widget.winfo_height(), (
                        name, original_height, field.winfo_height(), gui.format_widget.winfo_height())
                    assert field.winfo_width() >= field.winfo_reqwidth(), (name, field.winfo_width(), field.winfo_reqwidth())
                    assert gui.side_entry.winfo_ismapped() == (name in app.CUSTOM_SIZES)
                    assert int(gui.side_entry.cget('width')) == 6
                    if name in app.CUSTOM_SIZES:
                        assert gui.side_entry.winfo_height() == original_height
            setup = Setup(root, method=UPSCALING, upscaler=SEEDVR7, compute=compute)
            missing = {spec['path']: spec['size'] for spec in setup.models}
            with patch.object(app.download_view, 'confirm', return_value=False) as confirm:
                assert not gui.approve_setup(setup, SEEDVR7, missing, False)
                rows = confirm.call_args.args[1]
                for spec in setup.models:
                    assert (Path(spec['path']).name, spec['size']) in rows
                assert confirm.call_args.args[2] == language
            actual = gui.preview_size
            assert QHD in app.size_choices(FIBO2_TURBO)
            gui.preview_size = (1920,1080)
            option, idx = gui.scale_menu.choices[app.translate(QHD)]
            gui.update_dimensions()
            option.invoke(idx)
            assert gui.selected_size()[0] == QHD
            assert app.output_size(gui.preview_size,*gui.selected_size(),method=UPSCALING) == (2560,1440)
            assert UHD_8K in app.size_choices(FIBO2_TURBO)
            gui.size.set(app.translate(UHD_8K))
            option, idx = gui.scale_menu.choices[app.translate(UHD_8K)]
            for shape, target in [((1920,1080),(7680,4320)), ((800,1200),(2880,4320)),
                                  ((7680,4320),(7680,4320)), ((5000,1000),None)]:
                gui.preview_size = shape
                gui.update_dimensions()
                assert gui.selected_size()[0] == UHD_8K
                assert (option.entrycget(idx,'state') == 'normal') == bool(target)
                if target:
                    assert app.output_size(shape,*gui.selected_size(),method=UPSCALING) == target
            for shape in ((1920,1080),(1080,1920),(3840,2160),(768,512)):
                gui.preview_size = shape
                gui.size.set(app.translate(FULL_HD))
                gui.update_dimensions()
                option, idx = gui.scale_menu.choices[app.translate(FULL_HD)]
                assert option.entrycget(idx,'state')=='normal'
                assert gui.start_button.instate(['!disabled'])
            gui.preview_size = actual
            gui.size.set(app.translate(CUSTOM_SIZE))
            gui.side_pixels.set(str(max(gui.preview_size)))
            assert gui.start_button.instate(['!disabled'])
            gui.side_pixels.set(str(max(gui.preview_size)*2))
            assert gui.start_button.instate(['!disabled'])
            gui.size.set(app.translate(DOUBLE_SIZE))
            assert gui.start_button.instate(['!disabled'])
            gui.size.set(app.translate(FULL_HD))
            other = source.with_name('larger.png')
            with Image.new('RGB',(800,1200)) as large:
                large.save(other)
            original_sources = gui.sources
            gui.sources = [source,other]
            try:
                with patch.object(app.messagebox,'showinfo') as info, patch.object(gui,'setup_for_job',return_value=None) as setup:
                    gui.start_clicked()
                    info.assert_not_called()
                    setup.assert_called_once()
            finally:
                gui.sources = original_sources
                other.unlink()
            gui.size.set(app.translate(DOUBLE_SIZE))
            menu.invoke(METHODS[FIBO2_TURBO])
            assert has_choice_mark(menu, menu, METHODS[FIBO2_TURBO])
            assert menu.entrycget('FLUX', 'image') == str(menu.blank) and not has_choice_mark(menu, flux, 1)
            with patch.object(app.messagebox, 'askyesno', return_value=True):
                assert gui.offer_cpu_fallback('Test CPU fallback')
            assert 'FireRed' not in menu_labels(menu)
            flux = menu.nametowidget(menu.entrycget('FLUX', 'menu'))
            assert flux.index('end') == 0 and flux.entrycget(0, 'value') == METHODS[FLUX2]
        dialog = PreloadDialog(window, root, compute, False)
        try:
            # A native map/configure event may still be queued after idle layout.
            # Exercise the displayed controls, just as in package_preload.py.
            deadline = time.monotonic() + 2
            dialog.update()
            while not dialog.submit.winfo_viewable() and time.monotonic() < deadline:
                time.sleep(.015)
                dialog.update()
            assert FLUX3 in dialog.methods
            assert tuple(dialog.upscalers) == tuple(key for key in UPSCALERS if key != LANCZOS and (key != KANDINSKY or compute==NVIDIA))
            right_panel = dialog.upscaler_panel
            assert [child.cget('text') for child in right_panel.winfo_children()
                    if isinstance(child, ttk.Label)] == ['Upscaler']
            assert dialog.winfo_reqheight() <= dialog.winfo_screenheight(), dialog.winfo_reqheight()
            dialog.list_canvas.yview_moveto(1)
            dialog.update_idletasks()
            assert dialog.list_canvas.yview()[1] >= 0.999
            for control in (window, dialog, dialog.submit.master.master, dialog.submit.master,
                            *dialog.submit.master.winfo_children()):
                print(language, str(control), control.winfo_geometry(), control.winfo_reqwidth(),
                      control.winfo_reqheight(), control.winfo_viewable(), flush=True)
            assert dialog.submit.winfo_ismapped() and dialog.submit.winfo_viewable()
            for button in dialog.submit.master.winfo_children():
                x = button.winfo_rootx() - dialog.winfo_rootx()
                y = button.winfo_rooty() - dialog.winfo_rooty()
                assert button.winfo_viewable() and min(x, y) >= 0
                assert button.winfo_reqwidth() <= button.winfo_width() <= dialog.winfo_width() - x
                assert button.winfo_reqheight() <= button.winfo_height() <= dialog.winfo_height() - y
            print(f'{language} download dialog: {dialog.winfo_reqwidth()}x{dialog.winfo_reqheight()}.')
        finally:
            dialog.destroy()
    finally:
        if gui is None:
            window.destroy()
        else:
            gui.destroy_window()


def check_compute_settings(directory):
    import app

    @contextmanager
    def launch():
        gui = app.Application(TestWindow())
        try:
            yield gui
        finally:
            gui.destroy_window()

    def switch(gui, compute):
        gui.compute.set(compute)
        gui.choose_compute()

    def select(gui, method, size, upscaler):
        gui.method.set(app.translate(METHODS[method]))
        gui.choose_method()
        gui.size.set(app.translate(size))
        gui.upscaler.set(upscaler)
        assert gui.save_settings()

    def selected(gui):
        return gui.current_method, gui.size_choice(), gui.effective_upscaler()

    def mark(gui, name=None, *, custom=False):
        gui.update_processing_mark()
        key = app.processing_preset_key(name, custom=custom) if name else ''
        assert gui.processing_mark.get() == key, gui.processing_mark.get()
        if key:
            menu, index = gui.processing_menu.choices[key]
            assert has_choice_mark(gui.processing_menu, menu, index)

    settings = directory / 'compute-settings.json'
    gpu = MPS if MACOS else NVIDIA
    cpu_standard = (MICROSOFT, NO_RESCALE, LANCZOS)
    gpu_standard = (FIBO2_TURBO, ULTRA_HD, CLEARREALITY)
    detail_preset = (FIBO2_TURBO, ULTRA_HD, VOSR2)
    with patch.object(app, 'SETTINGS', settings), patch.object(app.messagebox, 'showinfo'):
        settings.write_text(json.dumps({'compute': CPU}), encoding='utf-8')
        with launch() as gui:
            assert selected(gui) == cpu_standard
            assert gui.upscale_options.instate(['disabled'])
            assert tuple(gui.builtin_processing_presets()) == ('Standard',)
            mark(gui, 'Standard')
            select(gui, DDCOLOR_TINY, DOUBLE_SIZE, LANCZOS)
            gui.load_processing_preset('Standard')
            assert selected(gui) == cpu_standard
            switch(gui, gpu)
            assert gui.active_compute == CPU and selected(gui) == cpu_standard
            gui.save_settings()
        with launch() as gui:
            assert gui.active_compute == gpu and selected(gui) == gpu_standard
            mark(gui, 'Standard')
            gui.method.set(app.translate(METHODS[UPSCALING]))
            gui.choose_method()
            assert selected(gui) == (UPSCALING, ULTRA_HD, NOMOS2_HQ)
            gui.processing_menu.invoke(app.translate('Detailrekonstruktion'))
            assert selected(gui) == detail_preset
            mark(gui, 'Detailrekonstruktion')
            gui.upscaler.set(NOMOS2_HQ)
            mark(gui)
            gui.upscaler.set(VOSR2)
            mark(gui, 'Detailrekonstruktion')
            gui.seed_value.set('42')
            mark(gui)
            gui.load_processing_preset('Standard')
            assert selected(gui) == gpu_standard
            mark(gui, 'Standard')

            # An unsupported preset value must never silently select another model.
            unavailable = dict(gui.builtin_processing_presets()['Standard'], upscaler='unknown-model')
            gui.processing_presets['Unavailable'] = unavailable
            gui.upscaler.set(VOSR2)
            before = selected(gui)
            with patch.object(app.messagebox, 'askyesno', return_value=False) as confirm:
                gui.load_processing_preset('Unavailable', custom=True)
                confirm.assert_called_once()
                assert selected(gui) == before
            with patch.object(app.messagebox, 'askyesno', return_value=True) as confirm:
                gui.load_processing_preset('Unavailable', custom=True)
                confirm.assert_called_once()
                assert gui.upscaler.get() == VOSR2
                assert not gui.processing_preset_matches(unavailable)
                assert unavailable['upscaler'] == 'unknown-model'
            gui.load_processing_preset('Standard')

        # An existing 1.2 configuration retains its explicitly selected model.
        settings.write_text(json.dumps({'compute': gpu, 'language': 'de', 'processing_by_compute': {'gpu': {
            'method': FIBO2_TURBO, 'scaling': {'restoration': {'size': ULTRA_HD, 'upscaler': NOMOS2_HQ}},
        }}, 'processing_presets': {'Old settings entry': {
            'method': FLUX2, 'size': FULL_HD, 'upscaler': LANCZOS,
        }}}), encoding='utf-8')
        app.change_file(settings.parent / 'presets', '.json', 'Detailrekonstruktion',
                        {'method': FLUX2, 'size': FULL_HD, 'upscaler': LANCZOS}, existing=False)
        with launch() as gui:
            assert selected(gui) == (FIBO2_TURBO, ULTRA_HD, NOMOS2_HQ)
            assert gui.upscale_options.cget('text') == NOMOS2_HQ
            assert int(gui.upscale_options.cget('width') or 0) == 0
            assert 'Old settings entry' not in gui.processing_presets
            gui.processing_menu.invoke('Detailrekonstruktion (eigenes Preset)')
            assert selected(gui) == (FLUX2, FULL_HD, LANCZOS)
            mark(gui, 'Detailrekonstruktion', custom=True)
            gui.processing_menu.invoke('Detailrekonstruktion')
            assert selected(gui) == detail_preset
        with launch() as gui:
            assert selected(gui) == detail_preset
            mark(gui, 'Detailrekonstruktion')

        # A settings file from 1.1 belongs to the device it was saved with.
        settings.write_text(json.dumps({'compute': gpu, 'method': FLUX2,
                                        'scaling': {'restoration': {'size': FULL_HD, 'upscaler': LANCZOS}}}),
                            encoding='utf-8')
        gpu_saved = (FLUX2, FULL_HD, LANCZOS)
        cpu_saved = (DDCOLOR_TINY, DOUBLE_SIZE, LANCZOS)
        with launch() as gui:
            assert selected(gui) == gpu_saved
            switch(gui, CPU)
        with launch() as gui:
            assert selected(gui) == cpu_standard
            select(gui, *cpu_saved)
            switch(gui, gpu)
        with launch() as gui:
            assert selected(gui) == gpu_saved
            with patch.object(app.messagebox, 'askyesno', return_value=True):
                assert gui.offer_cpu_fallback('GPU test')
            assert gui.active_compute == CPU and selected(gui) == gpu_saved
            select(gui, FIBO2_TURBO, NO_RESCALE, LANCZOS)
        with launch() as gui:
            assert gui.active_compute == gpu and selected(gui) == gpu_saved
            switch(gui, CPU)
        with launch() as gui:
            assert selected(gui) == cpu_saved
    print('CPU/GPU defaults, settings migration, restart switching and temporary fallback passed.')


if __name__ == '__main__':
    if (root / '_internal').is_dir():
        expected = set()
        for name in UPSCALERS:
            if name in (LANCZOS, SEEDVR2, SEEDVR7, KANDINSKY, VOSR2):
                continue
            setup = Setup(root, method=UPSCALING, upscaler=name, compute=CPU)
            for spec in setup.models:
                path = setup.download(spec, local_only=True)
                assert path and setup.valid(spec), spec['path']
                expected.add(path)
        assert set((root / 'models/upscale_models').iterdir()) == expected
    check_graphs()
    check_vosr_progress()
    with TemporaryDirectory() as directory:
        source = Path(directory) / 'reference.png'
        with Image.new('RGB', (200, 120)) as image:
            image.save(source)
        check_alignment(Path(directory))
        check_upscale_graphs(source, Path(directory))
        for language in ('de', 'en'):
            check_layout(source, language)
        check_compute_settings(Path(directory))
