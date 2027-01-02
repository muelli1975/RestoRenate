"""Portable desktop front end for RestoRenate."""
from __future__ import annotations
import ui_standard as ui
import windows_dpi
from dialog_buttons import DialogButton

import download_view
import ctypes
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import json
from preset_files import change_file, load_files
import os
from pathlib import Path
from queue import Empty, Queue
import secrets
import sys
from threading import Event, Lock, Thread
import time
import tkinter as tk
from tkinter import filedialog, font, simpledialog, ttk
import app_dialogs as messagebox
import traceback

from PIL import Image, ImageTk

from portable_paths import ROOT

from language import ENGLISH, LANGUAGE_LABELS, configure_language, translate
from comparison import Comparison, compose_comparison
from crop import CropRegion
from crop_dialog import edit_crops
from export_metadata import APP_NAME, APP_VERSION, MAX_SEED, parse_seed, seed_from_metadata
from imaging import EXTENSIONS, FORMATS, PreviewImageCache, collect, exiftool_executable, export_result_copy, normalize_output_format, open_photo, photo_size, save_result
from local_backend import Backend, BackendStartError
from look_controls import LookControls, open_controls
from looks import Look, catalog
from portable_setup import (AMD, COMPUTE_DEVICES, CPU, DEFAULT_COMPUTE, GPU_HINTS, LINUX, NVIDIA, SR_REQUIRED,
                            UNIX_RUNTIME, ComputeUnavailable, Setup, SetupCancelled, compute_label)
from nunchaku_setup import NUNCHAKU_CAPABILITIES, NUNCHAKU_GPU_REQUIRED
from assistant_backend import AssistantPreload, MODELS as ASSISTANT_MODELS, selected_device
from preload_models import PreloadProgress, choose_preloads, format_download_size, preload_label
from methods import (CLEARREALITY, COLORIZATION_METHODS, COLORIZATION_NAMES, CPU_METHODS, DDCOLOR, DEFAULT_METHOD, LANCZOS,
                     METHODS, METHOD_MENU_SECTIONS, MICROSOFT, NO_PROMPT, QWEN2509_NUNCHAKU,
                     TWO_IMAGE_METHODS, UPSCALE_MENU_SECTIONS, UPSCALERS, UPSCALING, VOSR2, KANDINSKY,
                     available_methods, resolve_upscaler, uses_comfy)
from sizes import (CUSTOM_SIZES, MAX_SIDE, NO_RESCALE, SIZE_CHOICES, ULTRA_HD, method_size,
                   needs_enlargement, output_size, restoration_size, size_choices, usable_for_upscale)
from photo_colors import Colorizer
from progress_track import ProgressTrack
from prompt_menu import PromptMenu
from prompt_assistant import PromptAssistant
from selection_menu import SelectionMenu
from model_hints import ModelHints
from theme import (APP_BG as BG, PANEL_BG as PANEL, SECONDARY_BG, HOVER_BG, BORDER,
                   TEXT as INK, MUTED, DISABLED, GOLD, GOLD_LIGHT, apply_theme, attach_tooltip, checkbox,
                   set_control_state)
from restoration import Client, export_look_variant, restore, select_models
from technical_logs import TechnicalLog, prepare_technical_logs
from titlebar import install_tk_titlebars, set_window_transitions_disabled

DEFAULT_PROMPT_NAME = 'Allround'
HOUDINI_PROMPT_NAME = 'Restaurieren und kolorieren 1'
# The two original workflows share this wording.
COLORIZE_START = 'restore and colorize this photo, remove the stains, dust spots, noise, scratches and stripes from the image, '
REPAIR_SECTIONS = 'ripped or torn sections, turning it into a high quality photograph'
EXAMPLE_PROMPTS = {
    HOUDINI_PROMPT_NAME: (
        f'{COLORIZE_START}fill in any gaps, {REPAIR_SECTIONS}, reversal film photography, '
        'remove stains and crease marks, repair gaps and fold or bends'
    ),
    'Restaurieren und kolorieren 2': f'{COLORIZE_START}fill in any {REPAIR_SECTIONS}',
}
PRESETS = {
    DEFAULT_PROMPT_NAME: (
        'Restore this photo. Improve clarity and bring back natural colors where needed. '
        'Preserve faces and natural texture.'
    ),
    **EXAMPLE_PROMPTS,
    'Restaurieren und kolorieren · Kurz': 'Colorize and restore this image.',
    'FLUX.2 [klein] 4B · Reparieren und kolorieren': (
        'repair and colorize the image. fix the cracks and fill in the missing areas.'
    ),
    'Motiv aus Bild 2 in Bild 1 einsetzen': (
        'Use image 1 as the base. Insert the main subject from image 2 into image 1. '
        'Preserve its recognizable features and match its scale, perspective, lighting, and shadows to the scene.'
    ),
    'Hintergrund aus Bild 2 übernehmen': (
        'Keep the main subject, its pose, and the framing from image 1. Replace the background with the setting '
        'from image 2. Blend edges, lighting, and shadows naturally.'
    ),
    'Porträt im Abendlicht': (
        'A photorealistic golden-hour portrait of the subject, shot on an 85mm f/1.4 lens, '
        'soft rim lighting from camera-left, shallow depth of field with creamy bokeh, warm amber tones, '
        'natural ultra-detailed skin texture with visible pores, editorial magazine style, 4k, aspect ratio 4:5.'
    ),
    'Schwarzweiß-Studioporträt': (
        'A classic black-and-white studio portrait of the subject, shot on a 105mm portrait lens, '
        'soft directional light from a large window, deep but detailed shadows, a plain charcoal-gray backdrop, '
        'fine 35mm film grain, crisp eyes, and natural skin texture. '
        'Preserve the subject’s facial features, expression, and pose.'
    ),
    'Analoger Farbfilm': (
        'Give this photo the look of a 1970s color negative scan. Use muted reds and greens, '
        'gently warm highlights, soft contrast, and fine visible film grain. '
        'Keep the original lighting direction, faces, and framing. Preserve detail in bright areas and deep shadows.'
    ),
}
MAX_VARIANTS = 100
VARIANT_COUNTS = {str(count): count for count in range(1, MAX_VARIANTS + 1)}
GPU_STANDARD_PRESET = {
    'method': DEFAULT_METHOD, 'preset': DEFAULT_PROMPT_NAME, 'prompt': PRESETS[DEFAULT_PROMPT_NAME], 'variants': 1,
    'size': ULTRA_HD, 'upscaler': CLEARREALITY,
}
BUILTIN_PROCESSING_PRESETS = {
    'Standard': GPU_STANDARD_PRESET,
    'Detailrekonstruktion': dict(GPU_STANDARD_PRESET, upscaler=VOSR2),
}
CPU_PROCESSING_PRESETS = {
    'Standard': {'method': MICROSOFT, 'size': NO_RESCALE, 'upscaler': LANCZOS},
}


def processing_preset_key(name, *, custom=False):
    return ('custom:' if custom else 'builtin:') + name


SETTINGS = ROOT / 'settings.json'
JOBS_LOG = ROOT / 'history' / 'jobs.jsonl'
FILE_TYPES = [('Bilddateien', ' '.join('*' + ext for ext in sorted(EXTENSIONS))), ('Alle Dateien', '*')]
ROTATION_CHOICES = (('90° links', -1), ('90° rechts', 1), ('180°', 2), ('Drehung zurücksetzen', None))
COLORIZATION_IDS = {name: method for method, name in COLORIZATION_NAMES.items()}
REFERENCE_PREVIEW_SIZE = (152, 104)
MIN_WINDOW_WIDTH = 950
START_WINDOW_WIDTH = 1280
START_WINDOW_HEIGHT = 860


def read_settings():
    try:
        loaded = json.loads(SETTINGS.read_text(encoding='utf-8'))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, ValueError):
        return {}


def nvidia_driver_available():
    try:
        driver = ctypes.CDLL('libcuda.so.1') if LINUX else ctypes.WinDLL('nvcuda.dll', winmode=0x00000800)
        count = ctypes.c_int()
        return (driver.cuInit(0) == 0 and
                driver.cuDeviceGetCount(ctypes.byref(count)) == 0 and count.value > 0)
    except (OSError, AttributeError):
        return False


def nvidia_nunchaku_available():
    if not nvidia_driver_available():
        return False
    try:
        driver = ctypes.WinDLL('nvcuda.dll', winmode=0x00000800)
        device = ctypes.c_int()
        major, minor = ctypes.c_int(), ctypes.c_int()
        # CUDA driver API attributes 75 and 76 are compute capability major and minor.
        return (driver.cuDeviceGet(ctypes.byref(device), 0) == 0
                and driver.cuDeviceGetAttribute(ctypes.byref(major), 75, device) == 0
                and driver.cuDeviceGetAttribute(ctypes.byref(minor), 76, device) == 0
                and (major.value, minor.value) in NUNCHAKU_CAPABILITIES)
    except (OSError, AttributeError):
        return False


def read_processing_presets(saved):
    if not isinstance(saved, dict):
        return {}
    return {name: preset for name, preset in saved.items()
            if isinstance(name, str) and name.strip() and name != 'Standard'
            and isinstance(preset, dict) and isinstance(preset.get('method'), str)
            and preset['method'] in METHODS}


def processing_mode(compute):
    return CPU if compute == CPU else 'gpu'


def read_processing_by_compute(settings, compute):
    saved = settings.get('processing_by_compute')
    if not isinstance(saved, dict):
        return {processing_mode(compute): {'method': settings.get('method'), 'scaling': settings.get('scaling')}}
    return {mode: saved[mode] for mode in (CPU, 'gpu') if isinstance(saved.get(mode), dict)}


def processing_device(method, device, colorizer_method):
    if device != 'CPU' and colorizer_method is not None:
        if method == MICROSOFT:
            return '{0} (Restaurierung) · CPU (Kolorierung)', device
        return 'CPU (Kolorierung) · {0} (Upscaler)', device
    return '{0}', device


class LocalizedText(tk.StringVar):
    def __init__(self):
        super().__init__()
        self.messages = ()

    def set(self, value):
        self.messages = ()
        super().set(value)

    def set_message(self, message, *values):
        self.set_messages((message, *values))

    def set_messages(self, *messages):
        self.messages = messages
        self.refresh()

    def refresh(self):
        if self.messages:
            super().set(''.join(translate(*message) for message in self.messages))


class FittedCaption(tk.Label):
    """Fit one line to the allocated width while retaining the full value."""

    def __init__(self, parent, textvariable, **options):
        super().__init__(parent, width=1, **options)
        self.source = textvariable
        self.font = font.Font(root=self, font=self.cget('font'))
        self.bind('<Configure>', self.refresh)
        self.source.trace_add('write', self.refresh)

    def refresh(self, *_args):
        text = self.source.get()
        width = max(0, self.winfo_width() - 4)
        measure = self.font.measure
        if measure(text) > width:
            if measure('…') > width:
                text = ''
            else:
                filename, separator, dimensions = text.rpartition(' · ')
                suffix = 0
                if separator and dimensions.endswith(' px'):
                    suffix = len(filename.rsplit(' ', 1)[-1]) + len(separator + dimensions)

                def elide(count):
                    right = min(count, max(suffix, count // 2))
                    return text[:count - right] + '…' + (text[-right:] if right else '')

                lo, hi = 0, len(text)
                while lo < hi:
                    count = (lo + hi + 1) // 2
                    if measure(elide(count)) <= width:
                        lo = count
                    else:
                        hi = count - 1
                text = elide(lo)
        if self.cget('text') != text:
            self.configure(text=text)


class ResetSettingsDialog(ui.DialogPlacement, simpledialog.Dialog):
    def body(self, master):
        from titlebar import set_program_icon
        set_program_icon(self)
        self.configure(background=PANEL)
        master.configure(background=PANEL)
        self.resizable(False, False)
        first = translate('Alle Programmeinstellungen sowie die Vorgaben für jedes Modell und Rechengerät werden auf die Standardwerte zurückgesetzt. Anschließend öffnet sich das Programmfenster neu.')
        second = translate('Ungespeicherte Eingaben werden verworfen. Eigene Presets, gespeicherte Prompts, Bilder und installierte Modelle bleiben erhalten.')
        ttk.Label(master, text=f'{first}\n\n{second}', wraplength='300p', justify='left', background=PANEL).pack(padx=ui.INSET, pady=(ui.INSET, ui.GAP_LABEL))

    def buttonbox(self):
        actions = tk.Frame(self, background=PANEL)
        actions.pack(anchor='e', padx=ui.INSET, pady=(ui.GAP_LABEL, ui.INSET))
        cancel = DialogButton(actions, name='cancel', text=translate('Abbrechen'), command=self.cancel)
        reset = DialogButton(actions, name='reset', text=translate('Alles zurücksetzen'), command=self.ok)
        cancel.pack(side='left', padx=(0, ui.GAP_CONTROL))
        reset.pack(side='left')
        self.initial_focus = cancel
        self.bind('<Escape>', self.cancel)

    def apply(self):
        self.result = True


class Application:
    def __init__(self, window):
        self.window = window
        windows_dpi.sync_dpi(window)
        self.px = px = windows_dpi.pixels(window)
        ui.install(window)
        sample = ROOT / 'test' / '1898_Houdini_Harry.jpg'
        show_sample = not SETTINGS.exists() and sample.is_file()
        self.assistant = None
        self.config = read_settings()
        self.language = configure_language(self.config.get('language'))
        self.window.title(f'{APP_NAME} – {APP_VERSION}')
        self.window.geometry(f'{px(START_WINDOW_WIDTH)}x{px(START_WINDOW_HEIGHT)}')
        self.compact_window = min(window.maxsize()[1], window.winfo_screenheight()) < px(860)
        self.minimum_size_job = None
        self.window.minsize(px(MIN_WINDOW_WIDTH), px(720))
        self.work_limit = ui.fit_window(window, px(START_WINDOW_WIDTH), px(START_WINDOW_HEIGHT),
                                        (px(MIN_WINDOW_WIDTH), px(720)))
        if self.work_limit and self.work_limit[1] < px(START_WINDOW_HEIGHT):
            self.compact_window = True
        self.window.configure(bg=BG)
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        install_tk_titlebars(window)
        saved_compute = self.config.get('compute')
        selected_compute = saved_compute if isinstance(saved_compute, str) and saved_compute in COMPUTE_DEVICES else DEFAULT_COMPUTE
        self.startup_compute = self.active_compute = selected_compute
        self.verified_compute = None
        self.compute = tk.StringVar(value=selected_compute)
        self.processing_by_compute = read_processing_by_compute(self.config, selected_compute)
        processing = self.processing_by_compute.get(processing_mode(selected_compute), {})
        selected_preset = processing.get('preset_selection', processing_preset_key('Standard'))
        self.active_processing_preset = selected_preset if isinstance(selected_preset, str) else ''
        previous_method = processing.get('method')
        self.method_ids = self.available_method_ids()
        default_method = self.builtin_processing_presets()['Standard']['method']
        self.current_method = previous_method if previous_method in self.method_ids.values() else default_method
        self.method = tk.StringVar(value=translate(METHODS[self.current_method]))
        self.scratches = tk.BooleanVar(value=bool(self.config.get('scratches', True)))
        self.faces = tk.BooleanVar(value=bool(self.config.get('faces', False)))
        self.microsoft_colorize = tk.BooleanVar()
        self.microsoft_colorizer = tk.StringVar()
        self.load_microsoft_colorization(self.config)
        self.variant_count = VARIANT_COUNTS.get(str(self.config.get('variants')), 1)
        self.variants = tk.StringVar(value=str(self.variant_count))
        self.custom = self.read_custom_presets(load_files(SETTINGS.parent / 'prompts', '.txt'))
        draft = self.config.get('prompt_draft')
        self.draft = draft if isinstance(draft, dict) and isinstance(draft.get('prompt'), str) else {}
        if show_sample:
            self.draft = {'preset': HOUDINI_PROMPT_NAME, 'prompt': PRESETS[HOUDINI_PROMPT_NAME]}
            if self.current_method == MICROSOFT:
                self.microsoft_colorize.set(True)
        self.processing_presets = read_processing_presets(load_files(SETTINGS.parent / 'presets', '.json'))
        self.seed = parse_seed(self.config.get('seed'))
        self.seed_value = tk.StringVar(value='')
        self.events = Queue()
        self.cancelled, self.stop_after = Event(), Event()
        self.stop_lock = Lock()
        self.more_results = False
        self.preload_cancelled = None
        self.preload_progress = None
        self.preload_download_paths = frozenset()
        self.preload_to_install = None
        self.preload_installing = False
        self.gpu_lock = Lock()
        self.backend = Backend(ROOT, compute=self.active_compute)
        self.action = None
        self.closing = False
        self.restart_requested = False
        self.sources = []
        self.crops = {}
        self.rotations = {}
        self.second_image = None
        self.second_rotation = 0
        self.second_crop = None
        self.second_thumbnail = None
        self.results = []
        self.preview_images = PreviewImageCache()
        self.result_records = {}
        self.index = -1
        self.last_result_index = -1
        self.stay_on_input = False
        self.status = LocalizedText()
        self.status.set_message('Bereit')
        self.input_value = tk.StringVar()
        last_input = self.config.get('input_folder')
        self.input_folder = last_input if isinstance(last_input, str) else ''
        self.output_in_source = tk.BooleanVar(value=self.config.get('output_in_source', True) is not False)
        self.automatic_output = tk.StringVar()
        saved_output = self.config.get('custom_output')
        self.custom_output = tk.StringVar(value=saved_output if isinstance(saved_output, str) else '')
        fmt = normalize_output_format(self.config.get('format')) or 'PNG'
        self.output_format = tk.StringVar(value=fmt)
        saved_scales = processing.get('scaling')
        self.scaling = {}
        if isinstance(saved_scales, dict):
            self.scaling = {key: saved_scales[key] for key in ('restoration', 'colorization', UPSCALING)
                            if isinstance(saved_scales.get(key), dict)}
        self.size_ids = {translate(choice): choice for choice in SIZE_CHOICES}
        self.size, self.side_pixels, self.upscaler = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.inactive_upscaler = tk.StringVar(value=translate('Aus'))
        self.dimensions = tk.StringVar()
        self.preview_source = None
        self.preview_size = None
        self.load_scaling()
        self.preset = tk.StringVar(value=translate(DEFAULT_PROMPT_NAME))
        self.elapsed = LocalizedText()
        self.device = LocalizedText()
        self.image_started = None
        self.caption = LocalizedText()
        self.caption.set_message('Wähle ein Bild oder einen Ordner.')
        self.result_position = tk.StringVar()
        self.controls = []
        self.labels = {}
        self.build()
        self.seed_value.trace_add('write', self.update_seed)
        self.dimensions.trace_add('write', self.schedule_window_minimum)
        self.navigation()
        self.variants.trace_add('write', self.variant_changed)
        self.size.trace_add('write', self.update_dimensions)
        self.side_pixels.trace_add('write', self.update_dimensions)
        self.update_size_controls()
        self.load_method_prompt()
        self.prompt.bind('<<Modified>>', self.prompt_changed)
        self.window.bind('<Button-1>', self.leave_editor_on_click, add='+')
        self.window.bind('<Escape>', self.compare.leave_zoom)
        self.window.bind('<F1>', lambda event: open_controls(self))
        self.window.bind('<Control-Key-0>', self.compare.fit)
        self.window.bind('<Control-Key-1>', lambda event: self.compare.full_size())
        self.window.bind('<Prior>', lambda event: self.browse_results(event, -1))
        self.window.bind('<Next>', lambda event: self.browse_results(event, 1))
        if show_sample:
            self.pick_sources(sample)
        self.window.after(75, self.poll)

    def labelled(self, widget, parent, text, **options):
        control = widget(parent, text=translate(text), **options)
        self.labels[control] = text
        return control

    def build(self):
        apply_theme(self.window)
        windows_dpi.scale_controls(self.window)
        ui.field_metrics(self.window, input_menus=True)
        px = self.px
        header = tk.Frame(self.window, bg=BG, padx=self.px(ui.INSET), pady=2 if self.compact_window else 4)
        header.pack(fill='x')
        self.header = header
        header.columnconfigure(1, weight=1)
        self.brand = tk.Frame(header, bg=BG)
        self.brand.grid(row=0, column=0, sticky='w')
        self.header_controls = tk.Frame(header, bg=BG)
        self.header_controls.grid(row=0, column=2, sticky='e')
        self.brand_title = tk.Label(self.brand, text=APP_NAME, bg=BG, fg=GOLD_LIGHT, font=ui.heading_font(self.window), pady=0)
        self.brand_title.grid(row=0, column=0, sticky='w')
        self.brand_subtitle = self.labelled(
            tk.Label, self.brand, 'Bildrestaurierung und -bearbeitung', bg=BG, fg=MUTED,
            font=ui.heading_font(self.window, subtitle=True), pady=0,
        )
        self.brand_subtitle.grid(row=0, column=1, sticky='w', padx=(px(ui.INSET), 0), pady=(px(ui.GAP_CONTROL), 0))
        menu_colors = dict(tearoff=False, background=SECONDARY_BG, foreground=INK,
                           activebackground=HOVER_BG, activeforeground=INK, disabledforeground=DISABLED)
        self.language_button = ttk.Menubutton(self.header_controls, text=LANGUAGE_LABELS[self.language])
        languages = tk.Menu(self.language_button, **menu_colors)
        for code, label in LANGUAGE_LABELS.items():
            languages.add_command(label=label, command=lambda code=code: self.change_language(code))
        self.language_button.configure(menu=languages)
        ui.field_width(self.language_button, 96, LANGUAGE_LABELS.values())
        ui.language_ticks(self.language_button, languages, tuple(LANGUAGE_LABELS.values()))
        self.language_button.pack(side='right', padx=(0, self.px(ui.GAP_CONTROL)))
        self.processing_button = ttk.Menubutton(self.header_controls, text='Presets')
        self.processing_mark = tk.StringVar(self.window)
        self.processing_menu = SelectionMenu(self.processing_button, self.processing_mark,
                                             postcommand=self.update_processing_mark, **menu_colors)
        self.processing_delete_menu = tk.Menu(self.processing_menu, **menu_colors)
        self.processing_button.configure(menu=self.processing_menu)
        self.processing_button.pack(side='right', padx=(0, self.px(ui.GAP_CONTROL)))
        self.compute_button = ttk.Menubutton(self.header_controls)
        self.update_compute_label()
        compute_menu = self.compute_menu = tk.Menu(self.compute_button, **menu_colors)
        for compute in COMPUTE_DEVICES:
            compute_menu.add_radiobutton(label=compute_label(compute), variable=self.compute, value=compute,
                                         command=self.choose_compute)
        self.compute_button.configure(menu=compute_menu)
        self.compute_button.pack(side='right', padx=(0, self.px(ui.GAP_CONTROL)))

        # Reserve both languages and the longest device label, including restart.
        # Only a width change may move the description to the second row.
        def fit_heading(event):
            subtitle = self.brand_subtitle
            subtitle_font = font.Font(root=header, font=subtitle.cget('font'))
            device = self.compute_button
            style = device.cget('style') or 'TMenubutton'
            face = font.Font(root=header, font=ttk.Style(header).lookup(style, 'font') or 'TkDefaultFont')
            device_width = device.winfo_reqwidth() + max(
                0, face.measure('Berechnung · AMD (ROCm) · experimentell ↻')
                - face.measure(str(device.cget('text'))))
            label = 'Bildrestaurierung und -bearbeitung'
            description = max(subtitle_font.measure(s) for s in (label, ENGLISH[label]))
            required = (2 * int(header.cget('padx')) + self.brand_title.winfo_reqwidth()
                        + px(24) + description + 4 + device_width + self.processing_button.winfo_reqwidth()
                        + self.language_button.winfo_reqwidth() + 3 * self.px(ui.GAP_CONTROL))
            stacked = event.width < required
            if stacked != bool(int(subtitle.grid_info()['row'])):
                subtitle.grid_configure(row=int(stacked), column=0 if stacked else 1,
                                        padx=(0 if stacked else px(ui.INSET), 0),
                                        pady=(0 if stacked else px(ui.GAP_CONTROL), 0))

        header.bind('<Configure>', fit_heading, add='+')
        self.controls.extend((self.language_button, self.processing_button, self.compute_button))
        self.refresh_processing_menu()

        # On narrow desktops the full LUT row plus the settings panel can
        # require 1028 px on a 1024 px screen. Keep the outer edges aligned
        # and the control widths intact. Reserve 12 fewer px before mapping.
        narrow = self.window.winfo_screenwidth() <= px(1080)
        panel_gap = px(ui.INSET if narrow else ui.GAP_SECTION)
        body_padding = px(ui.INSET)
        preview_padding = px(ui.GAP_CONTROL if narrow else ui.INSET)
        panel_inset, field_gap = self.px(ui.INSET), self.px(ui.GAP_CONTROL)
        style_font = ttk.Style(self.window).lookup('Input.TMenubutton', 'font') or 'TkDefaultFont'
        menu_font = font.Font(root=self.window, font=style_font)
        model_width = max(menu_font.measure(name) for name in UPSCALERS) + px(28) + field_gap
        size_style_font = ttk.Style(self.window).lookup('TCombobox', 'font') or 'TkDefaultFont'
        size_font = font.Font(root=self.window, font=size_style_font)

        def measure_sizes(choices):
            return max(size_font.measure(label) for choice in choices
                       for label in (choice, ENGLISH.get(choice, choice)))

        # Reserve space for both languages and for the numeric field in custom sizes.
        size_width = px(28) + max(measure_sizes(SIZE_CHOICES),
                              measure_sizes(CUSTOM_SIZES) + size_font.measure('000000') + px(15))
        settings_width = max(px(374), 2 * panel_inset + model_width + size_width)
        # Only the short-screen fallback needs a scroll gutter. Reserve it
        # before showing the window, including when a shorter model fits.
        short = self.work_limit and self.work_limit[1] < px(720)
        if short:
            settings_width += px(20)
        self.preview_width_offset = settings_width + panel_gap + 2 * (body_padding + preview_padding)
        body = tk.Frame(self.window, bg=BG, padx=body_padding)
        body.pack(fill='both', expand=True)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)
        settings_slot = tk.Frame(body, bg=PANEL, width=settings_width)
        settings_slot.grid(row=0, column=0, sticky='ns', padx=(0, panel_gap))
        settings_slot.pack_propagate(False)
        parent = settings_slot
        if short:
            actions = tk.Frame(settings_slot, bg=PANEL, padx=panel_inset, pady=self.px(ui.HALF_CONTROL))
            actions.pack(side='bottom', fill='x')
            actions.columnconfigure(0, weight=1)
            for edge in ('top', 'bottom'):
                tk.Frame(settings_slot, height=1, bg=BORDER).pack(side=edge, fill='x', padx=panel_inset)
            canvas = tk.Canvas(settings_slot, bg=PANEL, highlightthickness=0, bd=0, height=1, width=1)
            bar = ttk.Scrollbar(settings_slot, command=canvas.yview)
            canvas.configure(yscrollcommand=bar.set)
            canvas.pack(side='left', fill='both', expand=True)
            parent = canvas
        left = self.settings_panel = tk.Frame(parent, bg=PANEL, padx=panel_inset, pady=self.px(ui.HALF_CONTROL) if self.compact_window else self.px(ui.GAP_CONTROL))
        if short:
            item = canvas.create_window(0, 0, window=left, anchor='nw')

            def fit_form(_event):
                extent = max(canvas.winfo_height(), left.winfo_reqheight())
                if extent > canvas.winfo_height():
                    if not bar.winfo_manager():
                        bar.pack(side='right', fill='y', before=canvas)
                elif bar.winfo_manager():
                    bar.pack_forget()
                    canvas.yview_moveto(0)
                canvas.itemconfigure(item, width=canvas.winfo_width(), height=extent)
                canvas.configure(scrollregion=(0, 0, canvas.winfo_width(), extent))

            def scroll_form(event):
                if str(event.widget).startswith(str(left)) and event.widget.winfo_class() != 'Text':
                    canvas.yview_scroll(-1 if event.num == 4 or event.delta > 0 else 1, 'units')

            def reveal(event):
                w = event.widget
                if not str(w).startswith(str(left) + '.'):
                    return
                top = w.winfo_rooty() - canvas.winfo_rooty()
                bottom = top + w.winfo_height() - canvas.winfo_height()
                if top < 0 or bottom > 0:
                    canvas.yview_moveto(canvas.yview()[0] + (top if top < 0 else bottom) / max(1, left.winfo_height()))

            left.bind('<Configure>', fit_form, add='+')
            canvas.bind('<Configure>', fit_form, add='+')
            self.window.bind('<MouseWheel>', scroll_form, add='+')
            if self.window.tk.call("tk", "windowingsystem") == "x11":
                for seq in ("<Button-4>", "<Button-5>"):
                    self.window.bind(seq, lambda e: scroll_form(e) if isinstance(e.widget, ttk.Spinbox) else None, add="+")
            self.window.bind('<FocusIn>', reveal, add='+')
        else:
            left.pack(fill='both', expand=True)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(11, weight=1)

        def label(text, row, pad=(6, 2)):
            self.labelled(tk.Label, left, text, bg=PANEL, fg=INK, anchor='w', font=('Segoe UI', 10, 'bold')).grid(
                row=row, column=0, sticky='w', pady=pad,
            )

        def button(parent, title, command, **options):
            options.setdefault('style', 'Input.TButton')
            control = self.labelled(ttk.Button, parent, title, command=command, **options)
            self.controls.append(control)
            return control

        label('Eingabe', 0, (0, 2))
        entry = ttk.Entry(left, textvariable=self.input_value, state='readonly', style='Path.TEntry')
        entry.grid(row=1, column=0, sticky='ew')
        input_actions = tk.Frame(left, bg=PANEL)
        input_actions.grid(row=2, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        paths = tk.Frame(input_actions, bg=PANEL)
        paths.pack(fill='x')
        button(paths, 'Bild …', self.choose_photo, width=-1).pack(side='left')
        button(paths, 'Ordner …', self.choose_folder, width=-1).pack(side='left', padx=self.px(ui.HALF_CONTROL))
        self.crop_button = button(paths, 'Beschnitt …', self.edit_crop, state='disabled', width=-1)
        self.crop_button.pack(side='left')
        self.rotate_button = self.labelled(ttk.Menubutton, paths, 'Drehen', width=-1, style='Input.TMenubutton')
        self.rotate_button.pack(side='left', padx=(self.px(ui.GAP_LABEL), 0))
        rotations = self.rotation_menu = tk.Menu(self.rotate_button, **menu_colors)
        for caption, turn in ROTATION_CHOICES:
            rotations.add_command(label=translate(caption), command=lambda turn=turn: self.rotate_source(turn))
        self.rotate_button.configure(menu=rotations)
        self.build_second_image(input_actions, menu_colors)

        label('Ausgabeordner', 3)
        destination = tk.Frame(left, bg=PANEL)
        destination.grid(row=4, column=0, sticky='ew')
        self.output_mode = self.labelled(
            checkbox, destination, 'Unterordner im Eingabeordner verwenden',
            variable=self.output_in_source, command=self.update_output_controls,
        )
        self.output_mode.pack(anchor='w', pady=(0, self.px(ui.GAP_LABEL)))
        self.controls.append(self.output_mode)
        output_row = tk.Frame(destination, bg=PANEL)
        output_row.pack(fill='x')
        self.output_entry = ttk.Entry(output_row, style='Path.TEntry')
        self.output_entry.pack(side='left', fill='x', expand=True, padx=(0, self.px(ui.GAP_LABEL)))
        button(output_row, 'Auswählen …', self.choose_output).pack(side='right')
        self.update_output_controls()
        self.format_widget = ttk.Combobox(left, state='readonly', height=len(FORMATS))
        self.refresh_format_menu()
        self.format_widget.bind('<<ComboboxSelected>>', self.select_output_format)
        self.format_widget.grid(row=5, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        scaling = tk.Frame(left, bg=PANEL)
        scaling.grid(row=6, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        scaling.columnconfigure(0, weight=1, minsize=model_width)
        scaling.columnconfigure(1, weight=1, minsize=size_width)
        tk.Label(scaling, text='Upscaler', bg=PANEL, fg=INK, anchor='w').grid(
            row=0, column=0, sticky='ew', padx=(0, self.px(ui.GAP_CONTROL)))
        self.labelled(tk.Label, scaling, 'Zielgröße', bg=PANEL, fg=INK, anchor='w').grid(row=0, column=1, sticky='ew')
        self.upscale_options = ttk.Menubutton(scaling, textvariable=self.upscaler,
                                              style='Input.TMenubutton')
        self.upscale_menu = SelectionMenu(self.upscale_options, self.upscaler, **dict(menu_colors, disabledforeground=GOLD))
        self.upscale_options.configure(menu=self.upscale_menu)
        self.upscale_options.grid(row=1, column=0, sticky='ew', padx=(0, field_gap))
        self.upscale_hints = ModelHints(self.upscale_options, lambda: self.upscale_options.cget('text') if self.upscale_options.instate(['!disabled']) else None, lambda: self.language)
        self.upscale_hints.bind_menu(self.upscale_menu)
        self.refresh_upscale_menu()
        size_row = tk.Frame(scaling, bg=PANEL)
        size_row.grid(row=1, column=1, sticky='ew')
        self.size_widget = ttk.Combobox(size_row, textvariable=self.size, state='readonly', width=1)
        self.size_widget.pack(side='left', fill='x', expand=True)
        self.scale_button = ttk.Menubutton(size_row, textvariable=self.size, style='Target.TCombobox')
        self.scale_menu = SelectionMenu(self.scale_button,self.size,**menu_colors)
        self.scale_button.configure(menu=self.scale_menu)
        self.controls.append(self.scale_button)
        self.side_entry = ttk.Entry(size_row, textvariable=self.side_pixels, width=6)
        self.size_widget.bind('<<ComboboxSelected>>', self.scaling_changed)
        self.side_entry.bind('<FocusOut>', self.scaling_changed)
        self.side_entry.bind('<Return>', self.scaling_changed)
        self.controls.append(self.side_entry)
        tk.Label(left, textvariable=self.dimensions, bg=PANEL, fg=MUTED, anchor='w',
                 justify='left', wraplength=px(336)).grid(row=7, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        label('Verfahren', 8)
        self.preload_button = ttk.Button(left, text=translate('Modelle vorab laden …'),
                                         command=self.preload_clicked, style='Input.TButton')
        self.preload_button.grid(row=8, column=0, sticky='e', pady=(self.px(ui.GAP_LABEL), self.px(ui.GAP_LABEL)))
        self.method_widget = ttk.Menubutton(left, textvariable=self.method, style='Method.Input.TMenubutton',
                                            takefocus='ttk::takefocus')
        self.method_widget.grid(row=9, column=0, sticky='ew')
        self.method_menu_colors = dict(menu_colors, disabledforeground=GOLD)
        self.method_menu = SelectionMenu(self.method_widget, self.method, **self.method_menu_colors)
        self.method_widget.configure(menu=self.method_menu)
        self.controls.append(self.method_widget)
        self.refresh_method_menu()
        self.restoration_heading = self.labelled(
            tk.Label, left, 'Restaurierung', bg=PANEL, fg=INK, anchor='w', font=('Segoe UI', 10, 'bold'),
        )
        self.restoration_heading.grid(row=10, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), self.px(ui.GAP_LABEL)))
        self.prompt_header = tk.Frame(left, bg=PANEL)
        self.prompt_header.grid(row=10, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        self.prompt_header.columnconfigure(0, weight=1)
        self.prompt_button = ttk.Menubutton(self.prompt_header, text='Prompt', style='Prompt.Input.TMenubutton',
                                            takefocus=True)
        self.prompt_button.grid(row=0, column=0, sticky='w')
        self.assistant_button = self.labelled(ttk.Button, self.prompt_header, 'Prompt-Assistenz …',
                                              command=self.open_assistant, style='Input.TButton', width=-1)
        self.assistant_button.grid(row=0, column=1, sticky='e')
        self.preset_caption = tk.Label(self.prompt_header, textvariable=self.preset, bg=PANEL, fg=GOLD_LIGHT,
                                       anchor='w', justify='left', width=1, wraplength=px(300), padx=0, pady=0,
                                       borderwidth=0, highlightthickness=0)
        self.preset_caption.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(self.px(ui.GAP_LABEL), self.px(ui.GAP_LABEL)))
        self.preset_caption.bind('<Configure>', self.wrap_prompt_name)
        prompt_frame = tk.Frame(left, bg=PANEL)
        prompt_frame.grid(row=11, column=0, sticky='nsew')
        prompt_frame.grid_columnconfigure(0, weight=1)
        prompt_frame.grid_rowconfigure(0, weight=1)
        self.prompt = tk.Text(prompt_frame, height=2 if self.compact_window else 3, wrap='word', bg=SECONDARY_BG, fg=INK, insertbackground=INK,
                              selectbackground=HOVER_BG, selectforeground=INK, relief='flat', highlightthickness=1,
                              highlightbackground=BORDER, highlightcolor=GOLD_LIGHT,
                              padx=7, pady=6, font=('Segoe UI', 10), undo=True)
        self.prompt.grid(row=0, column=0, sticky='nsew')
        self.prompt_menu = PromptMenu(self.prompt, self.prompt_button, menu_colors, self.language)
        self.prompt_menu.root.configure(postcommand=self.refresh_prompt_menu)
        self.refresh_preset_names()
        self.microsoft_options = tk.Frame(prompt_frame, bg=PANEL)
        self.microsoft_options.grid(row=0, column=0, sticky='new')
        scratches = self.labelled(checkbox, self.microsoft_options, 'Kratzer reparieren', variable=self.scratches)
        scratches.pack(anchor='w', pady=(0, self.px(ui.GAP_LABEL)))
        faces = self.labelled(checkbox, self.microsoft_options, 'Gesichter verbessern',
                              variable=self.faces)
        faces.pack(anchor='w')
        colorization = tk.Frame(self.microsoft_options, bg=PANEL)
        colorization.pack(fill='x', pady=(self.px(ui.GAP_LABEL), 0))
        self.microsoft_colorize_control = self.labelled(
            checkbox, colorization, 'Kolorieren', variable=self.microsoft_colorize,
            command=self.microsoft_colorization_changed,
        )
        self.microsoft_colorize_control.pack(side='left', padx=(0, self.px(ui.GAP_CONTROL)))
        self.microsoft_colorizer_widget = ttk.Combobox(
            colorization, textvariable=self.microsoft_colorizer, values=tuple(COLORIZATION_IDS), width=1,
        )
        self.microsoft_colorizer_widget.pack(side='left', fill='x', expand=True)
        self.microsoft_colorizer_widget.bind('<<ComboboxSelected>>', self.microsoft_colorization_changed)
        self.controls.extend((scratches, faces, self.microsoft_colorize_control))
        self.labelled(tk.Label, self.microsoft_options, 'Klassische Restaurierung ohne Prompt', bg=PANEL,
                 fg=MUTED, anchor='w').pack(fill='x', pady=(self.px(ui.GAP_LABEL), 0))
        self.microsoft_options.grid_remove()
        self.variant_row = tk.Frame(left, bg=PANEL)
        self.variant_row.grid(row=13, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        self.labelled(tk.Label, self.variant_row, 'Varianten pro Bild', bg=PANEL, fg=INK).pack(side='left')
        validate_variants = self.window.register(lambda value: not value or value in VARIANT_COUNTS)
        self.variant_widget = ttk.Spinbox(
            self.variant_row, from_=1, to=MAX_VARIANTS, textvariable=self.variants, width=4,
            validate='key', validatecommand=(validate_variants, '%P'),
        )
        ui.field_width(self.variant_widget, 64, ("100",))
        self.variant_widget.pack(side='left', padx=(self.px(ui.GAP_CONTROL), 0))
        self.variant_widget.bind('<FocusOut>', self.finish_variant_edit)
        self.variant_widget.bind('<Return>', self.finish_variant_edit)
        tk.Label(self.variant_row, text=f'1–{MAX_VARIANTS}', bg=PANEL, fg=MUTED).pack(side='left', padx=(self.px(ui.GAP_CONTROL), 0))
        self.controls.append(self.variant_widget)
        self.seed_row = tk.Frame(left, bg=PANEL)
        self.seed_row.grid(row=14, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        tk.Label(self.seed_row, text='Seed', bg=PANEL, fg=INK).pack(side='left')
        self.seed_entry = ttk.Entry(self.seed_row, textvariable=self.seed_value, width=1, style='Seed.TEntry')
        ui.field_width(self.seed_entry, 168, ("18446744073709551615",))
        self.seed_entry.pack(side='left', fill='x', expand=True, padx=(self.px(ui.GAP_CONTROL), 0))
        attach_tooltip(self.seed_entry, lambda: translate('Leer lassen für Zufalls-Seed.'))
        self.clear_seed_button = self.labelled(ttk.Button, self.seed_row, 'Leeren',
                                               command=lambda: self.seed_value.set(''), width=-1, style='Input.TButton')
        self.clear_seed_button.pack(side='left', padx=(self.px(ui.GAP_LABEL), 0))
        self.seed_actions = tk.Frame(left, bg=PANEL)
        self.seed_actions.grid(row=15, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        self.last_seed_button = self.labelled(ttk.Button, self.seed_actions, 'Letzten übernehmen',
                                             command=lambda: self.seed_value.set(str(self.seed)), style='Input.TButton')
        self.last_seed_button.pack(side='left')
        self.png_seed_button = self.labelled(ttk.Button, self.seed_actions, 'Aus PNG übernehmen …',
                                            command=self.import_seed, style='Input.TButton')
        self.png_seed_button.pack(side='left', padx=(self.px(ui.GAP_CONTROL), 0))
        buttons = tk.Frame(actions if short else left, bg=PANEL)
        buttons.grid(row=0 if short else 16, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        self.start_button = ttk.Button(buttons, text='Start', command=self.start_clicked, style='Input.Primary.TButton')
        ui.action(self.start_button, "start")
        self.start_button.pack(side='left', fill='x', expand=True, padx=(0, self.px(ui.GAP_CONTROL)))
        self.stop_button = ttk.Button(buttons, text=self.stop_label(), command=self.stop, state='disabled',
                                      style='Input.TButton')
        self.stop_button.pack(side='right')
        self.update_seed()

        right = tk.Frame(body, bg=PANEL, padx=preview_padding, pady=self.px(ui.GAP_CONTROL))
        right.grid(row=0, column=1, sticky='nsew')
        top = self.compare_header = tk.Frame(right, bg=PANEL)
        top.pack(fill='x', pady=(0, self.px(ui.GAP_LABEL)))
        top.columnconfigure(1, weight=1)
        self.labelled(tk.Label, top, 'Vorher', fg=MUTED, bg=PANEL, width=1, anchor='w').grid(
            row=0, column=0, sticky='ew',
        )
        self.after_heading = tk.Label(top, text=translate('Nachher'), fg=INK, bg=PANEL, width=1, anchor='e')
        self.after_heading.grid(row=0, column=2, sticky='ew', padx=(0, self.px(ui.GAP_LABEL)))
        self.compare_save = self.labelled(ttk.Button, top, 'Vergleich speichern', style='Input.TButton',
                                         command=self.export_comparison, state='disabled', width=-1)
        self.compare_save.grid(row=0, column=3, sticky='e')
        attach_tooltip(self.compare_save, lambda: translate('Mit der aktuellen Teilung speichern'))
        self.copy_button = self.labelled(ttk.Button, top, 'Kopie exportieren …', command=self.export_copy,
                                         state='disabled', width=-1, style='Input.TButton')
        self.copy_button.grid(row=0, column=4, sticky='e', padx=(self.px(ui.GAP_LABEL), 0))
        attach_tooltip(self.copy_button, lambda: translate('Das ausgewählte gespeicherte Bild in voller Auflösung exportieren.'))
        self.result_caption = FittedCaption(top, self.caption, fg=MUTED, bg=PANEL, anchor='center')
        self.result_caption.grid(row=0, column=1, sticky='ew', padx=self.px(ui.GAP_CONTROL))
        top.bind('<Configure>', self.fit_compare_headings)
        self.fit_compare_headings()
        self.compare = Comparison(right)
        self.compare.pack(fill='both', expand=True)
        self.look_controls = LookControls(self, right, menu_colors)
        self.look_controls.frame.pack(fill='x', pady=(self.px(ui.GAP_LABEL), 0))
        self.build_result_navigation(right)

        if self.compact_window:
            # Only trim space above plain text. Bordered controls must
            # stay separated, including Seed and Start at 125% DPI.
            for control in left.grid_slaves():
                if isinstance(control, tk.Label) or control is scaling:
                    control.grid_configure(pady=0)

        footer = self.footer = tk.Frame(self.window, bg=PANEL, padx=self.px(ui.INSET),
                                        pady=self.px(ui.HALF_CONTROL) if self.compact_window else self.px(ui.GAP_CONTROL))
        footer.pack(side='bottom', before=body, fill='x', padx=self.px(ui.INSET), pady=(self.px(ui.GAP_LABEL), self.px(ui.GAP_LABEL)) if self.compact_window else (self.px(ui.GAP_CONTROL), self.px(ui.GAP_CONTROL)))
        job_info = tk.Frame(footer, bg=PANEL)
        job_info.pack(fill='x')
        help_slot = tk.Frame(job_info, bg=PANEL)
        help_slot.pack(side='left', padx=(0, self.px(ui.GAP_CONTROL)))
        help_slot.columnconfigure(0, minsize=px(112))
        help_slot.rowconfigure(0, minsize=px(28))
        self.labelled(ttk.Button, help_slot, 'F1 · Bedienhilfe', command=lambda: open_controls(self),
                      style='Input.TButton').grid(row=0, column=0, sticky='nsew')
        tk.Label(job_info, textvariable=self.elapsed, fg=MUTED, bg=PANEL, anchor='e').pack(side='right')
        tk.Label(job_info, textvariable=self.device, fg=MUTED, bg=PANEL).pack(side='right', padx=(self.px(ui.GAP_CONTROL), self.px(ui.INSET)))
        tk.Label(job_info, textvariable=self.status, fg=INK, bg=PANEL, anchor='w').pack(
            side='left', fill='x', expand=True,
        )
        self.progress_bar = ProgressTrack(footer, PANEL, GOLD, BORDER)
        self.progress_bar.pack(fill='x', pady=(self.px(ui.GAP_LABEL), 0))
        # A wrapping preset can take a line from the prompt without resizing
        # the panel. Recompute the minimum before the next manual resize.
        for section in (header, left, footer, self.look_controls.frame, self.preset_caption):
            section.bind('<Configure>', self.schedule_window_minimum, add='+')

    def schedule_window_minimum(self, *_args):
        if self.minimum_size_job is None:
            self.minimum_size_job = self.window.after_idle(self.update_window_minimum)

    def update_window_minimum(self):
        # A procedure change can resize the grid's request without resizing its frame.
        self.window.update_idletasks()
        self.minimum_size_job = None
        padding = self.footer.pack_info()['pady']
        if isinstance(padding, int):
            padding = (padding, padding)
        else:
            padding = self.window.tk.splitlist(padding)
        footer_gap = sum(self.window.winfo_pixels(value) for value in padding)
        content_height = sum(section.winfo_reqheight()
                             for section in (self.header, self.settings_panel, self.footer))
        preview_width = max(part.winfo_reqwidth() for part in
                            (self.look_controls.settings, self.look_controls.save_button,
                             self.browse_controls, self.preview_tools))
        width = max(self.px(MIN_WINDOW_WIDTH), self.preview_width_offset + preview_width)
        height = max(self.px(720), content_height + footer_gap)
        if self.work_limit:
            width = min(width, self.work_limit[0])
            height = min(height, self.work_limit[1])
        if (width, height) != self.window.minsize():
            self.window.minsize(width, height)

    def wrap_prompt_name(self, event):
        if self.preset_caption.winfo_pixels(self.preset_caption['wraplength']) != event.width:
            self.preset_caption.configure(wraplength=event.width)

    def fit_compare_headings(self, _event=None):
        measure = self.result_caption.font.measure
        caption = translate('Vergleich speichern')
        width = max(measure(translate(heading)) for heading in ('Vorher', 'Nachher', 'LUT-Vorschau')) + 4
        # Both action labels fit on their own row at the supported minimum width.
        if self.compare_save.cget('text') != caption:
            self.compare_save.configure(text=caption)
        actions_width = width + self.compare_save.winfo_reqwidth() + self.copy_button.winfo_reqwidth() + 2 * self.px(ui.GAP_LABEL)
        compact = self.compare_header.winfo_width() < 2 * actions_width + measure('Ergebnis.png · 1920 × 1080 px') + 16
        self.compare_header.columnconfigure(0, minsize=width if compact else actions_width)
        self.compare_header.columnconfigure(2, minsize=width + self.px(ui.GAP_LABEL))
        if int(self.result_caption.grid_info()['row']) != int(compact):
            self.result_caption.grid_configure(row=int(compact), column=0 if compact else 1,
                                               columnspan=5 if compact else 1)

    def build_result_navigation(self, right):
        navigation = self.result_navigation = tk.Frame(right, bg=PANEL)
        navigation.pack(fill='x', pady=(self.px(ui.GAP_LABEL), 0))
        navigation.columnconfigure(0, weight=1)
        browsing = self.browse_controls = tk.Frame(navigation, bg=PANEL)
        browsing.grid(row=0, column=0, sticky='w')
        self.preview_switch = ttk.Button(browsing, command=self.switch_preview, width=-10, style='Input.TButton')
        self.preview_switch.pack(side='left', padx=(0, self.px(ui.GAP_LABEL)))
        self.prev_button = self.labelled(ttk.Button, browsing, 'Zurück', command=lambda: self.move(-1),
                                         width=-1, style='Input.TButton')
        self.prev_button.pack(side='left', padx=(0, self.px(ui.GAP_LABEL)))
        self.next_button = self.labelled(ttk.Button, browsing, 'Weiter', command=lambda: self.move(1),
                                         width=-1, style='Input.TButton')
        self.next_button.pack(side='left')
        self.result_counter = tk.Label(browsing, textvariable=self.result_position, fg=INK, bg=PANEL, anchor='w')
        self.reuse_result_button = self.labelled(ttk.Button, browsing, 'Ergebnis weiterbearbeiten',
                                                command=self.reuse_result, state='disabled', style='Input.TButton')
        self.reuse_result_button.pack(side='left', padx=(self.px(ui.GAP_LABEL), 0))
        tools = self.preview_tools = tk.Frame(navigation, bg=PANEL)
        tools.grid(row=0, column=1, sticky='e')
        self.clear_history_button = self.labelled(
            ttk.Button, tools, 'Verlauf löschen …', command=self.clear_history, width=-1, style='Input.TButton',
        )
        self.clear_history_button.pack(side='left', padx=(0, self.px(ui.GAP_CONTROL)))
        self.labelled(ttk.Button, tools, '100 %', command=self.compare.full_size,
                      width=-1, style='Input.TButton').pack(side='left', padx=(0, self.px(ui.GAP_LABEL)))
        self.labelled(ttk.Button, tools, 'Ansicht einpassen', command=self.compare.fit,
                      width=-1, style='Input.TButton').pack(side='left')
        navigation.bind('<Configure>', self.fit_result_navigation)
        browsing.bind('<Configure>', self.fit_result_navigation)

    def fit_result_navigation(self, _event=None):
        needed = self.browse_controls.winfo_reqwidth() + self.preview_tools.winfo_reqwidth() + self.px(ui.GAP_LABEL)
        compact = self.result_navigation.winfo_width() < needed
        if self.preview_tools.grid_info()['row'] != int(compact):
            self.preview_tools.grid_configure(row=int(compact), column=0 if compact else 1,
                                              columnspan=2 if compact else 1, pady=(self.px(ui.GAP_LABEL) if compact else 0, 0))

    def build_second_image(self, parent, menu_colors):
        width, height = self.reference_size = tuple(map(self.px, REFERENCE_PREVIEW_SIZE))
        self.second_row = tk.Frame(parent, bg=SECONDARY_BG, height=height + self.px(8))
        self.second_row.pack_propagate(False)
        self.second_preview = tk.Canvas(self.second_row, width=width, height=height, bg=BG,
                                        highlightthickness=1, highlightbackground=BORDER)
        self.second_preview.pack(side='left', padx=self.px(ui.HALF_CONTROL))
        self.second_preview_item = self.second_preview.create_image(width / 2 + 1, height / 2 + 1)
        details = tk.Frame(self.second_row, bg=SECONDARY_BG)
        details.pack(side='left', fill='both', expand=True, pady=self.px(ui.HALF_CONTROL), padx=(0, self.px(ui.GAP_CONTROL)))
        self.labelled(tk.Label, details, 'Bild 2', bg=SECONDARY_BG, fg=INK, anchor='w').pack(fill='x')
        self.second_name = tk.Label(details, bg=SECONDARY_BG, fg=MUTED, anchor='w', width=1)
        self.second_name.pack(fill='x', expand=True)
        actions = tk.Frame(details, bg=SECONDARY_BG)
        actions.pack(fill='x')
        actions.columnconfigure((0, 1), weight=1, uniform="reference")
        self.second_button = ttk.Button(actions, command=self.choose_second_image, width=-1, style='Input.TButton')
        self.second_button.grid(row=0, column=0, sticky='ew')
        self.remove_second_button = self.labelled(ttk.Button, actions, 'Entfernen',
                                                   command=self.clear_second_image, width=-1, style='Input.TButton')
        self.remove_second_button.grid(row=0, column=1, sticky='ew', padx=(self.px(ui.GAP_LABEL), 0))
        self.second_crop_button = self.labelled(ttk.Button, actions, 'Beschnitt …',
                                               command=self.edit_second_crop, width=-1, style='Input.TButton')
        self.second_crop_button.grid(row=1, column=0, sticky='ew', pady=(self.px(ui.GAP_LABEL), 0))
        self.second_rotate_button = self.labelled(ttk.Menubutton, actions, 'Drehen', width=-1,
                                                  style='Input.TMenubutton')
        self.second_rotate_button.grid(row=1, column=1, padx=(self.px(ui.GAP_LABEL), 0), pady=(self.px(ui.GAP_LABEL), 0), sticky='ew')
        self.second_rotation_menu = tk.Menu(self.second_rotate_button, **menu_colors)
        for label, turns in ROTATION_CHOICES:
            self.second_rotation_menu.add_command(label=translate(label),
                                                  command=lambda turns=turns: self.rotate_second_image(turns))
        self.second_rotate_button.configure(menu=self.second_rotation_menu)

    def variant_changed(self, *_):
        self.variant_count = VARIANT_COUNTS.get(self.variants.get(), self.variant_count)
        self.update_seed()

    def finish_variant_edit(self, event=None):
        if not self.variants.get():
            self.variants.set(str(self.variant_count))

    def update_seed(self, *_args):
        self.seed_entry.configure(state='normal' if self.action is None else 'disabled')
        self.clear_seed_button.configure(state='normal' if self.action is None and self.seed_value.get() else 'disabled')
        self.png_seed_button.configure(state='normal' if self.action is None else 'disabled')
        self.last_seed_button.configure(state='normal' if self.seed is not None and self.action is None else 'disabled')
        if self.action is None:
            self.stop_button.configure(text=self.stop_label())

    def import_seed(self):
        title = translate('Aus PNG übernehmen …')
        path = filedialog.askopenfilename(parent=self.window, title=title, filetypes=[('PNG', '*.png')])
        if not path:
            return
        try:
            with Image.open(path) as image:
                if image.format != 'PNG':
                    raise ValueError(translate('Bitte eine PNG-Datei wählen.'))
                seed = seed_from_metadata(image.info)
                if seed is None:
                    raise ValueError(translate('In dieser PNG-Datei wurde kein eindeutiger Seed gefunden.'))
        except (OSError, ValueError, SyntaxError) as exc:
            messagebox.showinfo(title, str(exc), parent=self.window)
        else:
            self.seed_value.set(str(seed))

    def fixed_seed(self):
        value = self.seed_value.get().strip()
        seed = parse_seed(value)
        if value and seed is None:
            raise ValueError(translate('Der Seed muss eine ganze Zahl von 0 bis {0} sein.', MAX_SEED))
        return seed

    def scaling_changed(self, event=None):
        if not self.action:
            self.update_size_controls()
            self.save_settings()

    def refresh_upscale_menu(self):
        menu = self.upscale_menu
        menu.clear_entries()
        menu.add_choice(LANCZOS, LANCZOS, self.scaling_changed, menu=menu)
        menu.add_separator()
        for heading, upscalers in UPSCALE_MENU_SECTIONS:
            menu.add_heading(translate(heading))
            for upscaler in upscalers:
                if upscaler == KANDINSKY and self.active_compute != NVIDIA:
                    continue
                menu.add_choice(upscaler, upscaler, self.scaling_changed, menu=menu)
        menu.update_marks()

    def effective_upscaler(self, *, all_sources=False):
        method = self.current_method
        if self.size_choice() == NO_RESCALE:
            return LANCZOS
        upscaler = resolve_upscaler(method, self.upscaler.get())
        if upscaler == LANCZOS or not self.sources:
            return upscaler
        if not all_sources and len(self.sources) > 1:
            return upscaler
        try:
            size_choice = self.selected_size()
        except ValueError:
            return upscaler
        for source in self.sources:
            try:
                original = self.source_size(source)
                target = output_size(original, *size_choice, method=method)
            except (OSError, ValueError, SyntaxError):
                continue
            if needs_enlargement(restoration_size(original, method), target):
                return upscaler
        return LANCZOS

    def choose_compute(self):
        selection = self.compute.get()
        saved = self.save_settings()
        self.update_compute_label()
        if saved and selection != self.startup_compute:
            messagebox.showinfo(translate('Berechnung'),
                                translate(
                                    '{0} wird nach einem Neustart von {1} verwendet.',
                                    compute_label(selection), APP_NAME,
                                ),
                                parent=self.window)

    def update_compute_label(self):
        pending = self.compute.get() != self.startup_compute
        label = compute_label(self.active_compute)
        self.compute_button.configure(text=translate('Berechnung · {0}', label) + (' ↻' if pending else ''))

    def supports_nunchaku(self):
        return not UNIX_RUNTIME and self.active_compute == NVIDIA and nvidia_nunchaku_available()

    def available_method_ids(self):
        methods = available_methods(self.supports_nunchaku(), cpu=self.active_compute == CPU)
        return {translate(METHODS[method]): method for method in methods}

    def add_method_option(self, menu, method):
        value = translate(METHODS[method])
        self.method_menu.add_choice(COLORIZATION_NAMES.get(method, value), value, self.choose_method, menu=menu)

    def refresh_method_menu(self):
        menu = self.method_menu
        menu.clear_entries()
        available = set(self.method_ids.values())
        for heading, families in METHOD_MENU_SECTIONS:
            menu.add_heading(translate(heading))
            for family, methods in families:
                visible = [method for method in methods if method in available]
                if not visible:
                    continue
                target = menu
                if family is not None:
                    target = tk.Menu(menu, **self.method_menu_colors)
                    menu.add_category(family, target)
                for method in visible:
                    self.add_method_option(target, method)
            menu.add_separator()
        self.add_method_option(menu, UPSCALING)
        menu.update_marks()

    def offer_cpu_fallback(self, reason):
        self.status.set(reason.splitlines()[0])
        if self.current_method not in CPU_METHODS:
            messagebox.showerror(translate('Berechnung'), reason + '\n\n' +
                                 translate('Dieses Verfahren benötigt eine GPU. '
                                           'Im CPU-Modus stehen Edit-Modelle mit vier Schritten zur Wahl.'),
                                 parent=self.window)
            return False
        if not messagebox.askyesno(
                translate('Berechnung'),
                translate(
                    '{0}\n\nFür diese Sitzung auf CPU wechseln? Die Verarbeitung kann deutlich länger dauern.',
                    reason,
                ),
                parent=self.window, language=self.language, action=('Auf CPU wechseln', 'Switch to CPU')):
            return False
        if self.preload_installing:
            return False
        self.remember_compute_processing()
        self.backend.close()
        self.backend.compute = CPU
        self.active_compute = CPU
        if self.upscaler.get() == KANDINSKY:
            self.upscaler.set(LANCZOS)
        self.refresh_upscale_menu()
        self.update_compute_label()
        self.method_ids = self.available_method_ids()
        self.refresh_method_menu()
        self.refresh_processing_menu()
        self.status.set_message('CPU für diese Sitzung aktiv')
        return True

    def setup_for_job(self, upscaler):
        options = dict(method=self.current_method, faces=self.faces.get(), upscaler=upscaler,
                       colorization=self.microsoft_colorization())
        setup = Setup(ROOT, **options, compute=self.active_compute)
        missing_nvidia = (setup.comfy and self.active_compute == NVIDIA and (os.name == 'nt' or LINUX)
                          and not nvidia_driver_available())
        if upscaler == KANDINSKY and (self.active_compute != NVIDIA or missing_nvidia):
            messagebox.showerror(translate('Berechnung'), translate(SR_REQUIRED), parent=self.window)
            return None
        if self.current_method == QWEN2509_NUNCHAKU:
            if self.active_compute != NVIDIA or missing_nvidia:
                messagebox.showerror(translate('Berechnung'), translate(NUNCHAKU_GPU_REQUIRED), parent=self.window)
                return None
        elif setup.comfy and missing_nvidia:
            if not self.offer_cpu_fallback(translate(GPU_HINTS[NVIDIA])):
                return None
            setup = Setup(ROOT, **options, compute=self.active_compute)
        return setup

    def approve_setup(self, setup, upscaler, downloads, setup_runtime):
        rows = download_view.component_rows(downloads)
        if setup.comfy and setup.runtime is None and not setup.runtime_ready():
            rows.append(('ComfyUI · Python', None))
        return download_view.confirm(self.window, rows, self.language, translate(METHODS[setup.method]))

    def confirm_additional_download(self, name, amount, *, preloading=False):
        cancelled = self.preload_cancelled if preloading else self.cancelled
        answer = Queue(maxsize=1)
        kind = 'preload_approve' if preloading else 'approve_download'
        self.events.put((kind, (name, amount, answer)))
        while not cancelled.is_set():
            try:
                return answer.get(timeout=.1)
            except Empty:
                pass
        return False

    def preload_clicked(self):
        if self.closing:
            return
        if self.preload_progress is not None and self.preload_progress.winfo_exists():
            self.preload_progress.show()
            return
        assistant_device = selected_device(self.config.get('assistant_device'),
                                           sys.platform == 'win32' and nvidia_driver_available())
        selected = choose_preloads(self.window, ROOT, self.active_compute, self.supports_nunchaku(), assistant_device)
        if self.closing:
            return
        if selected:
            requests, downloads = selected
            self.preload_cancelled = Event()
            self.preload_download_paths = frozenset(downloads)
            self.preload_progress = PreloadProgress(self.window, self.cancel_preload, self.close_preload_progress)
            self.update_preload_button()
            Thread(target=self.preload, args=(requests, self.active_compute, downloads, []), daemon=True).start()

    def update_preload_button(self):
        label = 'Modelldownloads …' if self.preload_progress is not None else 'Modelle vorab laden …'
        self.preload_button.configure(text=translate(label))

    def close_preload_progress(self):
        self.preload_progress = None
        self.update_preload_button()

    def cancel_preload(self):
        self.preload_cancelled.set()
        self.preload_progress.cancelling()

    def preload(self, requests, compute, downloads, failures, *, install=False):
        pending = []
        backend_closed = False

        def notify(text):
            self.events.put(('preload_status', (text,)))

        def transfer(name, current, total, phase):
            detail = f'{format_download_size(current)} / {format_download_size(total)} · {name}'
            self.events.put(('preload_status', (phase, detail, 100 * current / total)))

        def confirm(name, amount):
            return self.confirm_additional_download(name, amount, preloading=True)

        try:
            for request in requests:
                if self.preload_cancelled.is_set():
                    break
                if isinstance(request, AssistantPreload):
                    label = ASSISTANT_MODELS[request.key]
                else:
                    method, faces, upscaler = request
                    label = preload_label(method, upscaler)
                try:
                    if isinstance(request, AssistantPreload):
                        setup = Setup(ROOT, notify=notify, transfer=transfer, cancelled=self.preload_cancelled.is_set,
                                      download_limits=downloads, confirm_download=confirm)
                        notify(label)
                        request.download(setup)
                        continue
                    setup = Setup(ROOT, notify=notify, transfer=transfer,
                                  cancelled=self.preload_cancelled.is_set, method=method, faces=faces,
                                  upscaler=upscaler, compute=compute, download_limits=downloads,
                                  confirm_download=confirm)
                    if not install and not setup.remaining_downloads() and not setup.runtime_needs_setup():
                        continue
                    notify(label)
                    if install:
                        if setup.comfy and compute == self.backend.compute and not backend_closed:
                            self.backend.close()
                            self.verified_compute = None
                            backend_closed = True
                        setup.ensure()
                    else:
                        setup.download_preload_files()
                        if not setup.ready():
                            pending.append((method, faces, upscaler))
                except SetupCancelled:
                    self.preload_cancelled.set()
                    break
                except (OSError, RuntimeError, ValueError) as exc:
                    TechnicalLog(ROOT / 'logs/application.log').write(traceback.format_exc() + '\n')
                    failures.append(f'{label} · {exc}')
        except Exception as exc:
            TechnicalLog(ROOT / 'logs/application.log').write(traceback.format_exc() + '\n')
            failures.append(str(exc))
        finally:
            self.events.put(('preload_stage_done', (pending, compute, downloads, failures)))

    def preload_event(self, kind, value):
        if kind == 'preload_stage_done':
            requests, _, _, failures = value
            self.preload_download_paths = frozenset()
            if requests and not self.preload_cancelled.is_set():
                self.preload_to_install = value
                if self.action:
                    self.preload_progress.update_status(
                        translate('Downloadphase abgeschlossen. Einrichtung startet nach der laufenden Bearbeitung.'),
                        percent=100 if not failures else None,
                    )
            else:
                self.finish_preload(failures)
        elif not self.preload_cancelled.is_set():
            if kind == 'preload_approve':
                self.preload_progress.ask(*value)
            elif kind == 'preload_status':
                self.preload_progress.update_status(*value)

    def install_pending_preloads(self):
        if self.preload_to_install is None:
            return
        requests, compute, downloads, failures = self.preload_to_install
        if self.preload_cancelled.is_set():
            self.finish_preload(failures)
        elif not self.action:
            self.preload_to_install = None
            self.preload_installing = True
            self.start_button.configure(state='disabled')
            self.preload_progress.update_status(translate('Laufzeit wird eingerichtet …'))
            Thread(target=self.preload, args=(requests, compute, downloads, failures),
                   kwargs={'install': True}, daemon=True).start()

    def finish_preload(self, failures):
        cancelled = self.preload_cancelled.is_set()
        self.preload_cancelled = None
        self.preload_to_install = None
        self.preload_installing = False
        if not self.closing:
            detail = ''
            if cancelled:
                message = translate('Einrichtung abgebrochen. Teil-Downloads bleiben erhalten.')
            elif failures:
                message = translate('Vorab-Laden mit Fehlern ({0}).', len(failures))
                detail = failures[0] + translate('\nDetails in logs/application.log.')
            else:
                message = translate('Einrichtung abgeschlossen.')
            self.preload_progress.finish(message, detail, success=not (cancelled or failures),
                                         dismiss_hidden=not failures)
            if not self.action:
                self.update_dimensions()

    def pick_sources(self, selected, *, remember_input=True):
        if not selected:
            return
        path = Path(selected).resolve()
        try:
            sources = collect(path)
            if not sources:
                raise ValueError(translate('Der Ordner enthält keine unterstützten Bilder.'))
        except (OSError, ValueError) as exc:
            messagebox.showerror(translate('Eingabe'), str(exc), parent=self.window)
            return
        source = sources[0]
        previews = PreviewImageCache()
        before = None
        try:
            before = previews.read(source)
        except (OSError, ValueError) as exc:
            if path.is_file():
                messagebox.showerror(translate('Eingabe'), str(exc), parent=self.window)
                return
            self.status.set_message('Vorschau für {0}: {1}', source.name, exc)
        self.preview_images = previews
        self.sources = sources
        self.crops = {}
        self.rotations = {}
        self.clear_second_image()
        self.preview_source = source
        self.preview_size = before.size if before else None
        self.update_dimensions()
        self.input_value.set(str(path))
        source_folder = path if path.is_dir() else path.parent
        if remember_input:
            self.input_folder = str(source_folder)
        self.automatic_output.set(str(source_folder / 'output'))
        self.results = self.saved_results(sources)
        self.index = len(self.results) - 1
        self.look_controls.load_input(use_kept=remember_input)
        if self.index >= 0:
            self.show_result(reset_divider=True)
        else:
            self.show_input(before)

    def show_input(self, before):
        self.compare.show(before, reset_divider=True)
        path = Path(self.input_value.get())
        if path.is_dir():
            count = len(self.sources)
            if count == 1:
                self.caption.set_message('1 Bild · {0}', self.preview_source.name)
            else:
                self.caption.set_message('{0} Bilder · {1}', count, self.preview_source.name)
        else:
            self.caption.set(path.name)
        self.navigation()

    def edit_crop(self):
        if self.action or not self.sources:
            return
        selected = self.results[self.index][0] if self.index >= 0 else self.preview_source
        result = edit_crops(self.window, self.sources, self.crops, selected, rotations=self.rotations)
        if result is None:
            return
        source, crops = result
        changed = crops != self.crops
        if not changed and source == self.preview_source and self.index < 0:
            return
        self.crops = crops
        self.preview_source = source
        if self.refresh_input_preview() and changed:
            self.status.set_message('Beschnitt übernommen.' if crops else 'Beschnitt zurückgesetzt.')

    def rotate_source(self, turns):
        if self.action or not self.sources:
            return
        source = self.results[self.index][0] if self.index >= 0 else self.preview_source
        previous = self.rotations.get(source, 0)
        rotation = 0 if turns is None else (previous + turns) % 4
        if rotation == previous:
            return
        if rotation:
            self.rotations[source] = rotation
        else:
            self.rotations.pop(source, None)
        if source in self.crops:
            self.crops[source] = self.crops[source].rotated(rotation - previous)
        self.preview_source = source
        if self.refresh_input_preview():
            self.status.set_message('Drehung übernommen.' if rotation else 'Drehung zurückgesetzt.')

    def choose_second_image(self):
        title = translate('Zweites Bild auswählen')
        name = filedialog.askopenfilename(parent=self.window, title=title,
                                         filetypes=[(translate(label), pattern) for label, pattern in FILE_TYPES])
        if not name:
            return
        try:
            self.set_second_image(Path(name).resolve())
        except (OSError, ValueError, SyntaxError) as exc:
            messagebox.showerror(title, str(exc), parent=self.window)

    def set_second_image(self, path, *, rotation=0, crop=None):
        if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            raise ValueError(translate('Bitte ein unterstütztes Bild auswählen.'))
        image, _ = open_photo(path, crop=crop, rotation=rotation)
        with image:
            scale = min(width / edge for width, edge in zip(self.reference_size, image.size))
            size = tuple(max(1, round(edge * scale)) for edge in image.size)
            with image.resize(size, Image.Resampling.LANCZOS) as preview:
                thumbnail = ImageTk.PhotoImage(preview, master=self.window)
        self.second_image = path
        self.second_rotation = rotation
        self.second_crop = crop
        self.second_thumbnail = thumbnail
        self.update_second_image()

    def clear_second_image(self):
        self.second_image = None
        self.second_rotation = 0
        self.second_crop = None
        self.second_thumbnail = None
        self.update_second_image()

    def rotate_second_image(self, turns):
        if self.action or self.second_image is None:
            return
        rotation = 0 if turns is None else (self.second_rotation + turns) % 4
        if rotation == self.second_rotation:
            return
        crop = self.second_crop.rotated(rotation - self.second_rotation) if self.second_crop else None
        try:
            self.set_second_image(self.second_image, rotation=rotation, crop=crop)
        except (OSError, ValueError, SyntaxError) as exc:
            messagebox.showerror(translate('Drehen'), str(exc), parent=self.window)

    def edit_second_crop(self):
        path = self.second_image
        if self.action or path is None:
            return
        crops = {path: self.second_crop} if self.second_crop else {}
        result = edit_crops(self.window, (path,), crops, path, rotations={path: self.second_rotation})
        if result is not None:
            try:
                self.set_second_image(path, rotation=self.second_rotation, crop=result[1].get(path))
            except (OSError, ValueError, SyntaxError) as exc:
                messagebox.showerror(translate('Beschnitt …'), str(exc), parent=self.window)

    def update_second_image(self):
        if self.current_method not in TWO_IMAGE_METHODS:
            self.second_row.pack_forget()
            return
        if not self.second_row.winfo_manager():
            self.second_row.pack(fill='x', pady=(self.px(ui.GAP_LABEL), 0))
        path = self.second_image
        self.second_button.configure(text=translate('Bild …'),
                                     state='normal' if self.sources and not self.action else 'disabled')
        self.second_name.configure(text=path.name if path else translate('Kein Bild ausgewählt'))
        self.second_preview.itemconfigure(self.second_preview_item, image=self.second_thumbnail or '')
        self.second_rotate_button.configure(state='normal' if path and not self.action else 'disabled')
        self.remove_second_button.configure(state='normal' if path and not self.action else 'disabled')
        self.second_crop_button.configure(
            state='normal' if path and not self.action else 'disabled',
            style='Input.Primary.TButton' if self.second_crop else 'Input.TButton',
        )

    def refresh_input_preview(self, *, look=None):
        if self.index < 0 and self.look_controls.keep.get():
            look = self.look_controls.armed()
        self.index = -1
        source = self.preview_source
        try:
            before = self.preview_images.read(source, crop=self.crops.get(source), rotation=self.rotations.get(source, 0))
        except (OSError, ValueError, SyntaxError) as exc:
            before = None
            self.status.set_message('Vorschau für {0}: {1}', source.name, exc)
        self.preview_size = before.size if before is not None else None
        self.update_dimensions()
        self.look_controls.set_look(look)
        self.show_input(before)
        return before is not None

    def source_size(self, source):
        crop = self.crops.get(source)
        if crop is not None:
            return crop.size
        if source == self.preview_source and self.preview_size is not None:
            return self.preview_size
        return photo_size(source, rotation=self.rotations.get(source, 0))

    def clear_history(self):
        if self.action or self.closing:
            return
        title = translate('Auftragsverlauf löschen')
        if not messagebox.askyesno(
            title,
            translate(
                'Den gesamten Auftragsverlauf löschen?\n\n'
                'Die Zuordnung bisheriger Ergebnisse und ihre gespeicherten Beschnitte gehen verloren. '
                'Die exportierten Bilder bleiben auf der Festplatte.'
            ),
            
            parent=self.window, language=self.language, action=('Verlauf löschen', 'Clear history'),
        ):
            return
        try:
            JOBS_LOG.unlink(missing_ok=True)
        except OSError as exc:
            messagebox.showerror(title, translate('Der Auftragsverlauf konnte nicht gelöscht werden.\n\n{0}', exc),
                                 parent=self.window)
            return
        self.results.clear()
        self.result_records.clear()
        self.preview_images.clear()
        self.last_result_index = -1
        if self.sources and self.index >= 0:
            self.refresh_input_preview()
        else:
            self.index = -1
            self.navigation()
        self.status.set_message('Auftragsverlauf gelöscht.')

    def saved_results(self, sources):
        source_set = set(sources)
        recorded = {}
        self.result_records.clear()
        try:
            with JOBS_LOG.open(encoding='utf-8', errors='replace') as log:
                for line in log:
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(entry, dict) or entry.get('status') != 'ok':
                        continue
                    source = entry.get('source')
                    output = entry.get('output')
                    if not isinstance(source, str) or not isinstance(output, str):
                        continue
                    output = Path(output)
                    recorded.pop(output, None)
                    turn = entry.get('source_rotation', 0)
                    if type(turn) is not int or not 0 <= turn <= 3:
                        turn = 0
                    if Path(source) in source_set and output.is_absolute():
                        recorded[output] = Path(source), CropRegion.from_record(entry), turn
                        self.result_records[output] = entry
        except OSError:
            pass
        results = []
        for output, (source, crop, turn) in recorded.items():
            if source not in source_set or not output.is_absolute():
                continue
            try:
                if output.is_file():
                    results.append((source, output, crop, turn))
                else:
                    self.result_records.pop(output, None)
            except OSError:
                continue
        return results

    def input_dialog_folder(self):
        if self.input_folder and Path(self.input_folder).is_dir():
            return self.input_folder
        return str(ROOT)

    def choose_photo(self):
        filetypes = [(translate(label), pattern) for label, pattern in FILE_TYPES]
        self.pick_sources(filedialog.askopenfilename(parent=self.window, title=translate('Bild auswählen'),
                                                     initialdir=self.input_dialog_folder(), filetypes=filetypes))

    def choose_folder(self):
        self.pick_sources(filedialog.askdirectory(parent=self.window, title=translate('Eingabeordner auswählen'),
                                                 initialdir=self.input_dialog_folder()))

    def update_output_controls(self):
        automatic = self.output_in_source.get()
        variable = self.automatic_output if automatic else self.custom_output
        state = 'readonly' if automatic else 'normal'
        self.output_entry.configure(textvariable=variable, state='disabled' if self.action else state)

    def choose_output(self):
        folder = self.custom_output.get().strip() or self.automatic_output.get().strip()
        candidate = Path(folder) if folder else Path.home()
        initial = next((p for p in (candidate, *candidate.parents) if p.is_dir()), Path.home())
        path = filedialog.askdirectory(parent=self.window, title=translate('Ausgabeordner auswählen'),
                                       initialdir=str(initial))
        if path:
            self.custom_output.set(path)
            self.output_in_source.set(False)
            self.update_output_controls()

    @property
    def presets(self):
        return {**PRESETS, **self.custom}

    def refresh_preset_names(self):
        self.preset_labels = {name: translate(name) for name in PRESETS}
        reserved = {*self.preset_labels.values(), translate('Eigener Text')}
        for name in self.custom:
            label = name
            if label in reserved:
                label = translate('{0} (eigener Prompt)', name)
                number = 2
                while label in reserved or label in self.custom:
                    label = translate('{0} (eigener Prompt {1})', name, number)
                    number += 1
            self.preset_labels[name] = label
            reserved.add(label)
        self.preset_ids = {label: name for name, label in self.preset_labels.items()}

    def preset_key(self):
        return self.preset_ids.get(self.preset.get(), 'Eigener Text')

    def reserved_preset(self, name):
        return name in PRESETS

    def read_custom_presets(self, saved):
        if not isinstance(saved, dict):
            return {}
        return {name: prompt for name, prompt in saved.items()
                if isinstance(name, str) and name.strip() and isinstance(prompt, str)
                and not self.reserved_preset(name)}

    def remember_prompt(self):
        if self.current_method not in NO_PROMPT:
            prompt = self.prompt.get('1.0', 'end-1c')
            if self.draft or prompt != PRESETS[DEFAULT_PROMPT_NAME]:
                self.draft = {'prompt': prompt, 'preset': self.preset_key()}

    def scaling_group(self):
        method = self.current_method
        if method in COLORIZATION_METHODS:
            return 'colorization'
        return UPSCALING if method == UPSCALING else 'restoration'

    def remember_scaling(self):
        self.scaling[self.scaling_group()] = dict(
            size=self.size_choice(), side_pixels=self.side_pixels.get(), upscaler=self.upscaler.get(),
        )

    def remember_compute_processing(self):
        self.remember_scaling()
        # A session-only CPU fallback keeps the job's options in memory.
        if self.active_compute == self.startup_compute:
            self.processing_by_compute[processing_mode(self.active_compute)] = dict(
                method=self.current_method, scaling=self.scaling.copy(),
                preset_selection=self.active_processing_preset,
            )

    def load_scaling(self, preset=None):
        method = self.current_method
        values = self.scaling.get(self.scaling_group()) if preset is None else preset
        if values is None:
            standard = self.builtin_processing_presets()['Standard']
            values = standard if method == standard['method'] else {}
        self.size.set(translate(method_size(method, values.get('size'))))
        self.side_pixels.set(str(values.get('side_pixels') or 2160))
        chosen = resolve_upscaler(method, values.get('upscaler'))
        if chosen == KANDINSKY and self.active_compute != NVIDIA:
            chosen = resolve_upscaler(method)
        self.upscaler.set(chosen)

    def size_choice(self):
        return method_size(self.current_method, self.size_ids.get(self.size.get()))

    def selected_size(self):
        choice = self.size_choice()
        if choice not in CUSTOM_SIZES:
            return choice, 2160
        value = self.side_pixels.get().strip()
        if not value.isascii() or not value.isdecimal() or len(value) > 5:
            raise ValueError(translate('Zielgröße ungültig'))
        return choice, int(value)

    def update_dimensions(self, *args):
        choice = self.size_choice()
        pure = self.current_method == UPSCALING
        if pure:
            for name in size_choices(UPSCALING):
                entry = self.scale_menu.choices.get(translate(name))
                if entry:
                    menu, index = entry
                    menu.entryconfigure(index, state='normal' if usable_for_upscale(self.preview_size, name) else 'disabled')
        if not self.action:
            self.start_button.configure(state='disabled' if self.preload_installing else 'normal')
        if choice in CUSTOM_SIZES:
            self.side_entry.pack(side='left', padx=(self.px(ui.GAP_CONTROL), 0))
        else:
            self.side_entry.pack_forget()
        active_scale = choice != NO_RESCALE
        self.inactive_upscaler.set(translate('Aus'))
        self.upscale_options.configure(textvariable=self.upscaler if active_scale else self.inactive_upscaler,
                                       state='normal' if active_scale and not self.action else 'disabled')
        if self.preview_size is None:
            self.dimensions.set('')
            return
        input_width, input_height = self.preview_size
        try:
            selection = self.selected_size()
            width, height = output_size(self.preview_size, *selection, method=self.current_method)
        except ValueError as exc:
            output = str(exc) if pure else translate('Zielgröße ungültig')
            if pure and not self.action:
                self.start_button.configure(state='disabled')
        else:
            if active_scale and len(self.sources) <= 1:
                working = restoration_size(self.preview_size, self.current_method)
                if not needs_enlargement(working, (width, height)):
                    self.inactive_upscaler.set(translate('Direkt speichern') if working == (width, height) else LANCZOS)
                    self.upscale_options.configure(textvariable=self.inactive_upscaler, state='disabled')
            output = translate('Ausgabe {0} × {1} px', width, height)
        photo = ''
        if len(self.sources) > 1:
            photo = ' · ' + translate('Bild {0}/{1}', self.sources.index(self.preview_source) + 1, len(self.sources))
        self.dimensions.set(translate('Eingabe {0} × {1} px · {2}{3}', input_width, input_height, output, photo))

    def update_size_controls(self):
        choices = tuple(map(translate, size_choices(self.current_method)))
        self.size_widget.configure(values=choices)
        pure = self.current_method == UPSCALING
        if pure and tuple(self.scale_menu.choices) != choices:
            self.scale_menu.clear_entries()
            for name in choices:
                self.scale_menu.add_choice(name,name,self.scaling_changed,menu=self.scale_menu)
            self.scale_menu.update_marks()
        active, inactive = (self.scale_button,self.size_widget) if pure else (self.size_widget,self.scale_button)
        inactive.pack_forget()
        if not active.winfo_manager():
            self.side_entry.pack_forget()
            active.pack(side='left',fill='x',expand=True)
        self.update_dimensions()

    def load_microsoft_colorization(self, settings):
        model = settings.get('microsoft_colorizer', DDCOLOR)
        valid = model in COLORIZATION_METHODS
        self.microsoft_colorizer.set(COLORIZATION_NAMES[model if valid else DDCOLOR])
        self.microsoft_colorize.set(valid and settings.get('microsoft_colorize') is True)

    def microsoft_colorization_settings(self):
        return dict(microsoft_colorize=self.microsoft_colorize.get(),
                    microsoft_colorizer=COLORIZATION_IDS[self.microsoft_colorizer.get()])

    def microsoft_colorization(self):
        if self.current_method == MICROSOFT and self.microsoft_colorize.get():
            return COLORIZATION_IDS[self.microsoft_colorizer.get()]
        return None

    def update_microsoft_colorization(self):
        self.microsoft_colorizer_widget.configure(
            state='readonly' if not self.action and self.microsoft_colorize.get() else 'disabled',
        )

    def microsoft_colorization_changed(self, _event=None):
        self.update_microsoft_colorization()
        self.save_settings()

    def load_method_prompt(self):
        self.schedule_window_minimum()
        if self.assistant is not None and self.assistant.winfo_exists():
            self.assistant.controls()
        method = self.current_method
        self.update_second_image()
        self.stop_button.configure(text=self.stop_label())
        self.microsoft_options.grid_remove()
        self.restoration_heading.grid_remove()
        if method in NO_PROMPT:
            if method == MICROSOFT:
                self.restoration_heading.grid()
                self.update_microsoft_colorization()
                self.microsoft_options.grid()
            for widget in (self.prompt_header, self.prompt, self.variant_row, self.seed_row, self.seed_actions):
                widget.grid_remove()
            return
        for widget in (self.prompt_header, self.prompt, self.variant_row, self.seed_row, self.seed_actions):
            widget.grid()
        saved_prompt = self.draft.get('prompt')
        saved_preset = self.draft.get('preset')
        if isinstance(saved_prompt, str):
            presets = self.presets
            current = saved_preset if isinstance(saved_preset, str) and presets.get(saved_preset) == saved_prompt else None
            if current is None:
                current = next((name for name, text in presets.items() if text == saved_prompt), 'Eigener Text')
        else:
            current = DEFAULT_PROMPT_NAME
            saved_prompt = PRESETS[current]
        self.preset.set(self.preset_labels.get(current, translate(current)))
        self.prompt.delete('1.0', 'end')
        self.prompt.insert('1.0', saved_prompt)
        self.prompt.edit_modified(False)

    def choose_method(self):
        self.remember_prompt()
        self.remember_scaling()
        self.current_method = self.method_ids[self.method.get()]
        self.load_scaling()
        self.update_size_controls()
        self.load_method_prompt()
        self.save_settings()

    def open_assistant(self):
        if self.closing or self.current_method in NO_PROMPT:
            return
        if self.assistant is not None and self.assistant.winfo_exists():
            self.assistant.lift()
            return
        self.assistant = PromptAssistant(self, has_cuda=sys.platform == 'win32' and nvidia_driver_available())

    def refresh_prompt_menu(self):
        menu = self.prompt_menu.root
        menu.delete(0, 'end')
        menu.add_cascade(label=translate('Satzbausteine'), menu=self.prompt_menu.blocks)
        menu.add_separator()
        for label in self.preset_ids:
            menu.add_radiobutton(label=label, variable=self.preset, value=label,
                                 selectcolor=GOLD_LIGHT, command=self.choose_preset)
        menu.add_separator()
        menu.add_command(label=translate('Prompt speichern …'), command=self.save_preset)

    def choose_preset(self):
        value = self.presets.get(self.preset_key())
        if value is not None:
            self.prompt.delete('1.0', 'end')
            self.prompt.insert('1.0', value)
            self.prompt.edit_modified(False)
            self.draft = {'prompt': value, 'preset': self.preset_key()}
            self.save_settings()

    def prompt_changed(self, event):
        if self.prompt.edit_modified():
            self.prompt.edit_modified(False)
            selected = self.presets.get(self.preset_key())
            if selected != self.prompt.get('1.0', 'end-1c'):
                self.preset.set(translate('Eigener Text'))

    def leave_editor_on_click(self, event):
        focused = self.window.focus_get()
        if focused is self.prompt and event.widget not in (self.prompt, self.prompt_button):
            self.window.focus_set()
        elif focused in (self.variant_widget, self.seed_entry) and event.widget is not focused:
            self.window.focus_set()

    def change_preset_file(self, folder, suffix, name, value, entries):
        try:
            change_file(SETTINGS.parent / folder, suffix, name, value, existing=name in entries)
        except OSError as exc:
            self.status.set_message('Einstellungen konnten nicht gespeichert werden: {0}', exc)
            return False
        return True

    def save_preset(self):
        value = self.prompt.get('1.0', 'end-1c').strip()
        if not value:
            return
        title = translate('Prompt speichern')
        name = messagebox.askstring(title, translate('Name für den Prompt'), parent=self.window, language=self.language)
        if not name or not name.strip():
            return
        name = name.strip()
        if self.reserved_preset(name):
            messagebox.showinfo(title, translate('Bitte einen eigenen Namen verwenden.'), parent=self.window)
            return
        if name in self.custom and not messagebox.askyesno(title, translate('„{0}“ ersetzen?', name), parent=self.window, language=self.language, action=('Ersetzen', 'Replace')):
            return
        if not self.change_preset_file('prompts', '.txt', name, value, self.custom):
            return
        self.custom[name] = value
        self.refresh_preset_names()
        self.preset.set(self.preset_labels[name])
        self.draft = {'prompt': value, 'preset': name}
        if self.save_settings() and self.action is None:
            self.status.set_message('Prompt „{0}“ gespeichert.', name)

    def builtin_processing_presets(self):
        return CPU_PROCESSING_PRESETS if self.active_compute == CPU else BUILTIN_PROCESSING_PRESETS

    def refresh_processing_menu(self):
        self.processing_menu.clear_entries()
        self.processing_delete_menu.delete(0, 'end')
        available = set(self.method_ids.values())
        builtin = self.builtin_processing_presets()
        for name, preset in builtin.items():
            self.processing_menu.add_choice(
                translate(name), processing_preset_key(name), lambda key=name: self.load_processing_preset(key),
                menu=self.processing_menu,
                state='normal' if preset['method'] in available else 'disabled',
            )
        builtin_labels = {translate(name) for name in builtin}
        for name, preset in self.processing_presets.items():
            label = translate('{0} (eigenes Preset)', name) if name in builtin_labels else name
            self.processing_menu.add_choice(
                label, processing_preset_key(name, custom=True),
                lambda key=name: self.load_processing_preset(key, custom=True), menu=self.processing_menu,
                state='normal' if preset['method'] in available else 'disabled',
            )
        self.processing_menu.add_separator()
        self.processing_menu.add_command(label=translate('Aktuelle Einstellungen speichern …'), command=self.save_processing_preset)
        if self.processing_presets:
            for name in self.processing_presets:
                self.processing_delete_menu.add_command(label=name, command=lambda key=name: self.delete_processing_preset(key))
            self.processing_menu.add_cascade(label=translate('Eigenes Preset löschen'), menu=self.processing_delete_menu)

        self.processing_menu.add_separator()
        self.processing_menu.add_command(label=translate('Alle Einstellungen zurücksetzen …'), command=self.reset_settings)

    def update_processing_mark(self):
        self.processing_menu.entryconfigure('end', state='normal' if self.can_reset_settings() else 'disabled')
        key = self.active_processing_preset
        kind, _, name = key.partition(':')
        presets = self.processing_presets if kind == 'custom' else self.builtin_processing_presets()
        preset = presets.get(name)
        self.processing_mark.set(key if key in self.processing_menu.choices and preset
                                 and self.processing_preset_matches(preset) else '')

    def processing_preset_matches(self, preset):
        method = self.current_method
        if preset['method'] != method or ('upscaler' in preset and preset['upscaler'] not in UPSCALERS):
            return False
        try:
            size, side = self.selected_size()
            seed = self.fixed_seed() if method not in NO_PROMPT else None
            preset_side = int(preset.get('side_pixels') or 2160) if size in CUSTOM_SIZES else 2160
        except (TypeError, ValueError):
            return False
        if (size != method_size(method, preset.get('size')) or side != preset_side
                or self.upscaler.get() != resolve_upscaler(method, preset.get('upscaler'))
                or self.look_controls.armed() != self.processing_preset_look(preset)):
            return False
        fmt = normalize_output_format(preset.get('format'))
        if fmt is not None and self.output_format.get() != fmt:
            return False
        if method == MICROSOFT:
            colorizer = preset.get('microsoft_colorizer', DDCOLOR) if preset.get('microsoft_colorize') is True else None
            return (self.scratches.get() == (preset.get('scratches', True) is True)
                    and self.faces.get() == (preset.get('faces') is True)
                    and self.microsoft_colorization() == (colorizer if colorizer in COLORIZATION_METHODS else None))
        if method in NO_PROMPT:
            return True
        prompt = preset.get('prompt')
        return (seed == parse_seed(preset.get('seed'))
                and self.variant_count == VARIANT_COUNTS.get(str(preset.get('variants')), 1)
                and (not isinstance(prompt, str) or not prompt.strip()
                     or self.prompt.get('1.0', 'end-1c').strip() == prompt.strip()))

    @staticmethod
    def processing_preset_look(preset):
        saved_look = preset.get('lut')
        if isinstance(saved_look, dict):
            key, strength = saved_look.get('id'), saved_look.get('strength')
            if isinstance(key, str) and key in catalog() and type(strength) is int and 1 <= strength <= 100:
                return Look(key, strength)
        return None

    def save_processing_preset(self):
        if self.action:
            return
        method = self.current_method
        preset = {'method': method, 'format': self.output_format.get()}
        if method not in NO_PROMPT:
            prompt = self.prompt.get('1.0', 'end-1c')
            if not prompt.strip():
                messagebox.showinfo('Preset', translate('Bitte einen Prompt eingeben.'), parent=self.window)
                return
            self.finish_variant_edit()
            preset.update(prompt=prompt, preset=self.preset_key(), variants=self.variant_count)
            try:
                seed = self.fixed_seed()
            except ValueError as exc:
                messagebox.showinfo('Seed', str(exc), parent=self.window)
                return
            if seed is not None:
                preset['seed'] = seed
        try:
            size, side_pixels = self.selected_size()
            if not 1 <= side_pixels <= MAX_SIDE:
                raise ValueError
        except ValueError:
            messagebox.showinfo('Preset', translate(
                                                          'Bitte eine Seitenlänge zwischen 1 und {0} px eingeben.',
                                                          MAX_SIDE,
                                                      ),
                                parent=self.window)
            return
        preset.update(size=size, side_pixels=side_pixels, upscaler=self.upscaler.get())
        if look := self.look_controls.armed():
            preset['lut'] = look.record()
        if method == MICROSOFT:
            preset.update(scratches=self.scratches.get(), faces=self.faces.get())
            preset.update(self.microsoft_colorization_settings())

        name = messagebox.askstring('Preset', translate('Name für das Preset'), parent=self.window, language=self.language)
        name = name.strip() if name else ''
        if not name:
            return
        if name in BUILTIN_PROCESSING_PRESETS and name not in self.processing_presets:
            messagebox.showinfo('Preset', translate('Bitte einen eigenen Namen verwenden.'), parent=self.window)
            return
        if name in self.processing_presets and not messagebox.askyesno(
            'Preset', translate('„{0}“ ersetzen?', name), parent=self.window, language=self.language, action=('Ersetzen', 'Replace'),
        ):
            return
        if not self.change_preset_file('presets', '.json', name, preset, self.processing_presets):
            return
        self.processing_presets[name] = preset
        self.active_processing_preset = processing_preset_key(name, custom=True)
        saved = self.save_settings()
        self.refresh_processing_menu()
        if saved:
            self.status.set_message('Preset „{0}“ gespeichert.', name)

    def load_processing_preset(self, name, *, custom=False):
        if self.action:
            return
        builtin = None if custom else self.builtin_processing_presets().get(name)
        preset = builtin or self.processing_presets.get(name)
        if preset is None or preset['method'] not in self.method_ids.values():
            return
        if 'upscaler' in preset and (preset['upscaler'] not in UPSCALERS
                                    or preset['upscaler'] not in self.upscale_menu.choices):
            replacement = self.upscaler.get()
            if replacement not in self.upscale_menu.choices:
                replacement = resolve_upscaler(preset['method'])
            if not messagebox.askyesno('Preset', translate(
                'Der Upscaler in diesem Preset ist nicht verfügbar. Für diese Anwendung „{0}“ verwenden?',
                replacement), parent=self.window, language=self.language, action=('Upscaler verwenden', 'Use upscaler')):
                return
            preset = dict(preset, upscaler=replacement)
        self.remember_prompt()
        self.remember_scaling()
        method = preset['method']
        self.current_method = method
        self.method.set(translate(METHODS[method]))
        fmt = normalize_output_format(preset.get('format'))
        if fmt is not None:
            self.output_format.set(fmt)
            self.refresh_format_menu()
        look = self.processing_preset_look(preset)
        if look is not None and self.index >= 0:
            self.show_original()
        self.look_controls.set_look(look)
        if look is not None:
            self.look_controls.update_kept_look()
        self.look_controls.refresh()
        self.load_scaling(preset)
        if method == MICROSOFT:
            self.scratches.set(preset.get('scratches', True) is True)
            self.faces.set(preset.get('faces') is True)
            self.load_microsoft_colorization(preset)
        if method not in NO_PROMPT:
            self.variants.set(str(VARIANT_COUNTS.get(str(preset.get('variants')), 1)))
            prompt = preset.get('prompt')
            if isinstance(prompt, str) and prompt.strip():
                self.draft = {'prompt': prompt, 'preset': preset.get('preset')}
            seed = parse_seed(preset.get('seed'))
            self.seed_value.set('' if seed is None else str(seed))
        self.update_seed()
        self.update_size_controls()
        self.load_method_prompt()
        self.active_processing_preset = processing_preset_key(name, custom=builtin is None)
        if self.save_settings():
            self.status.set_message('Preset „{0}“ geladen.', name)

    def delete_processing_preset(self, name):
        if self.action or name not in self.processing_presets:
            return
        if messagebox.askyesno('Preset', translate('„{0}“ löschen?', name), parent=self.window, language=self.language, action=('Löschen', 'Delete')):
            if not self.change_preset_file('presets', '.json', name, None, self.processing_presets):
                return
            del self.processing_presets[name]
            if self.active_processing_preset == processing_preset_key(name, custom=True):
                self.active_processing_preset = ''
            self.save_settings()
            self.refresh_processing_menu()

    def assistant_working(self):
        return self.assistant is not None and self.assistant.winfo_exists() and self.assistant.busy

    def can_reset_settings(self):
        return not (self.closing or self.action is not None or self.preload_cancelled is not None
                    or self.assistant_working())

    def reset_settings(self):
        if not self.can_reset_settings():
            return
        if not ResetSettingsDialog(self.window, translate('Alle Einstellungen zurücksetzen?')).result:
            return
        try:
            SETTINGS.unlink(missing_ok=True)
        except OSError as exc:
            messagebox.showerror(translate('Alle Einstellungen zurücksetzen'),
                                 translate('Die Einstellungen konnten nicht zurückgesetzt werden.') + '\n' + str(exc), parent=self.window)
            return
        self.restart_requested = True
        self.closing = True
        self.finish_close()

    def save_settings(self):
        self.remember_prompt()
        self.remember_compute_processing()
        data = dict(input_folder=self.input_folder, output_in_source=self.output_in_source.get(),
                    custom_output=self.custom_output.get().strip(),
                    format=self.output_format.get(), seed=self.seed, compute=self.compute.get(),
                    processing_by_compute=self.processing_by_compute, prompt_draft=self.draft,
                    language=self.language,
                    variants=str(self.variant_count),
                    scratches=self.scratches.get(), faces=self.faces.get(),
                    lut={'strength': self.look_controls.look().strength}, **self.microsoft_colorization_settings())
        for key in ('assistant_model', 'assistant_gguf', 'assistant_device', 'export_profile', 'export_folder'):
            if self.config.get(key):
                data[key] = self.config[key]
        stage = SETTINGS.with_suffix('.tmp')
        try:
            SETTINGS.parent.mkdir(parents=True, exist_ok=True)
            stage.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            stage.replace(SETTINGS)
        except OSError as exc:
            self.status.set_message('Einstellungen konnten nicht gespeichert werden: {0}', exc)
            return False
        return True

    def start_clicked(self):
        if self.action:
            self.cancelled.set()
            self.start_button.configure(state='disabled')
            self.stop_button.configure(state='disabled')
            self.status.set_message('Abbruch läuft …')
            return
        if self.preload_installing:
            return
        if not self.sources:
            messagebox.showinfo(translate('Eingabe'), translate('Bitte ein Bild oder einen Ordner auswählen.'), parent=self.window)
            return
        self.finish_variant_edit()
        output = self.automatic_output if self.output_in_source.get() else self.custom_output
        output_text = output.get().strip()
        no_prompt = self.current_method in NO_PROMPT
        prompt = '' if no_prompt else self.prompt.get('1.0', 'end-1c').strip()
        if not output_text or (not prompt and not no_prompt):
            message = translate('Bitte einen Ausgabeordner auswählen.') if not output_text else translate('Bitte einen Prompt eingeben.')
            messagebox.showinfo('Start', message, parent=self.window)
            return
        folder = Path(output_text).expanduser().resolve()
        if folder == Path(self.input_value.get()).resolve():
            messagebox.showinfo(translate('Ausgabeordner'), translate('Bitte einen separaten Ausgabeordner wählen.'), parent=self.window)
            return
        try:
            first_size = self.source_size(self.sources[0])
        except (OSError, ValueError, SyntaxError):
            first_size = (1, 1)
        try:
            size_choice = self.selected_size()
            if self.current_method == UPSCALING:
                # Check the whole batch before downloads or writes. Never silently omit a file.
                for source in self.sources:
                    try:
                        output_size(self.source_size(source), *size_choice, method=UPSCALING)
                    except (ValueError, OSError, SyntaxError) as exc:
                        raise ValueError(f'{source.name} · {exc}') from exc
            else:
                output_size(first_size, *size_choice, method=self.current_method)
        except ValueError as exc:
            messagebox.showinfo(translate('Zielgröße'), str(exc), parent=self.window)
            return
        try:
            seed = None if no_prompt else self.fixed_seed()
        except ValueError as exc:
            messagebox.showinfo('Seed', str(exc), parent=self.window)
            return
        upscaler = self.effective_upscaler(all_sources=True)
        setup = self.setup_for_job(upscaler)
        if setup is None:
            return
        variants = 1 if no_prompt else self.variant_count
        second_image = self.second_image if self.current_method in TWO_IMAGE_METHODS else None
        second_rotation = self.second_rotation if second_image is not None else 0
        job = (tuple(self.sources), folder, self.output_format.get(), prompt, seed, variants,
               self.scratches.get(), size_choice, self.crops.copy(), self.rotations.copy(), second_image, second_rotation,
               self.second_crop if second_image is not None else None, self.look_controls.armed())
        self.launch(job, upscaler=upscaler, setup=setup)

    def export_copy(self):
        if self.action or self.index < 0:
            return
        source, result, _, _ = self.results[self.index]
        profiles = {translate(key): key for key in FORMATS}
        last = normalize_output_format(self.config.get('export_profile')) or 'WebP Standard'
        selected = tk.StringVar(self.window, value=translate(last))
        title = translate('Kopie exportieren …')
        filename = filedialog.asksaveasfilename(
            parent=self.window, title=title, initialdir=self.config.get('export_folder') or str(result.parent),
            initialfile=result.stem, filetypes=[(label, '*' + FORMATS[key][1]) for label, key in profiles.items()],
            typevariable=selected, defaultextension=FORMATS[last][1],
        )
        if not filename:
            return
        profile = profiles.get(selected.get(), last)
        suffix = FORMATS[profile][1]
        destination = Path(filename)
        if not destination.suffix:
            destination = destination.with_suffix(suffix)
            if destination.exists() and not messagebox.askyesno(
                title, translate('Vorhandene Datei ersetzen?'), parent=self.window,
                language=self.language, action=('Ersetzen', 'Replace'),
            ):
                return
        extension = destination.suffix.lower()
        if {'.jpeg': '.jpg', '.tiff': '.tif'}.get(extension, extension) != suffix:
            messagebox.showerror(title, translate('Die Dateiendung passt nicht zum gewählten Format.'), parent=self.window)
            return
        settings = self.result_records.get(result, {}).get('settings')
        self.start_worker('export', self.work_export_copy, source, result, destination, profile, settings)

    def work_export_copy(self, source, result, destination, profile, settings):
        try:
            tool = None if profile == 'PNG' else exiftool_executable(ROOT)
            _, warning = export_result_copy(source, result, destination, profile, tool, settings, self.cancelled.is_set)
            self.events.put(('copy_saved', (profile, str(destination.parent))))
            messages = [('Kopie gespeichert · {0}', destination.name)]
            if warning:
                messages.append((' · {0} mit Metadatenhinweisen', 1))
            self.events.put(('done', messages))
        except InterruptedError:
            self.events.put(('done', [('Bearbeitung abgebrochen.',)]))
        except Exception as exc:
            TechnicalLog(ROOT / 'logs/application.log').write(traceback.format_exc() + '\n')
            self.events.put(('error', str(exc)))
        finally:
            self.events.put(('idle', (False, None)))

    def export_comparison(self):
        if self.action or self.compare.before_image is None:
            return
        if self.compare.after_image is None and self.compare.look_basis is None:
            return
        folder = self.automatic_output if self.output_in_source.get() else self.custom_output
        if not folder.get().strip():
            messagebox.showinfo(translate('Ausgabeordner'), translate('Bitte einen Ausgabeordner auswählen.'), parent=self.window)
            return
        destination = Path(folder.get().strip()).expanduser().resolve()
        if destination == Path(self.input_value.get()).resolve():
            messagebox.showinfo(translate('Ausgabeordner'), translate('Bitte einen separaten Ausgabeordner wählen.'), parent=self.window)
            return
        if self.index >= 0:
            source, result, crop, rotation = self.results[self.index]
        else:
            source, result = self.preview_source, None
            crop, rotation = self.crops.get(source), self.rotations.get(source, 0)
        preview_size = (self.compare.winfo_width(), self.compare.winfo_height())
        self.start_worker('comparison', self.work_comparison, source, result, crop, rotation, self.compare.look,
                          self.compare.fraction, destination, self.output_format.get(), preview_size)

    def work_comparison(self, source, result, crop, rotation, look, fraction, folder, fmt, preview_size):
        try:
            with ExitStack() as photos:
                before, dpi = open_photo(source, crop=crop, rotation=rotation)
                photos.enter_context(before)
                after = photos.enter_context(open_photo(result)[0]) if result else before
                composite = photos.enter_context(
                    compose_comparison(before, after, fraction, look, preview_size=preview_size)
                )
                if self.cancelled.is_set():
                    self.events.put(('done', [('Bearbeitung abgebrochen.',)]))
                    return
                tool = None if fmt == 'PNG' else exiftool_executable(ROOT)
                output, warning = save_result(composite, source, folder, fmt, dpi, tool, labels=('Comparison',))
            messages = [('Vergleich gespeichert: {0}', output.name)]
            if warning:
                messages.append((' · {0} mit Metadatenhinweisen', 1))
            self.events.put(('done', messages))
        except Exception as exc:
            TechnicalLog(ROOT / 'logs/application.log').write(traceback.format_exc() + '\n')
            self.events.put(('error', str(exc)))
        finally:
            self.events.put(('idle', (False, None)))

    def create_lut_variant(self):
        if self.action or not self.look_controls.available:
            return
        look = self.look_controls.armed()
        if look is None:
            return
        output = self.automatic_output if self.output_in_source.get() else self.custom_output
        if not output.get().strip():
            messagebox.showinfo(translate('Ausgabeordner'), translate('Bitte einen Ausgabeordner auswählen.'), parent=self.window)
            return
        folder = Path(output.get().strip()).expanduser().resolve()
        if folder == Path(self.input_value.get()).resolve():
            messagebox.showinfo(translate('Ausgabeordner'), translate('Bitte einen separaten Ausgabeordner wählen.'), parent=self.window)
            return
        if self.index >= 0:
            source, result, crop, rotation = self.results[self.index]
        else:
            source = self.preview_source
            result = None
            crop, rotation = self.crops.get(source), self.rotations.get(source, 0)
        base = result or source
        parent = self.result_records.get(base, {})
        self.start_worker('lut', self.work_lut, source, base, crop, rotation, folder, self.output_format.get(), look, parent)

    def work_lut(self, source, base, crop, rotation, folder, output_format, look, parent):
        record = {'source': str(source), 'format': output_format, 'device': 'CPU',
                  'utc': datetime.now(timezone.utc).isoformat(), 'method': 'LUT'}
        ok = False
        try:
            self.events.put(('device', ('{0}', 'CPU')))
            self.events.put(('image_started', time.monotonic()))
            exiftool = None if output_format == 'PNG' else exiftool_executable(ROOT)
            output, warning = export_look_variant(
                source, base, crop, rotation, folder, output_format, exiftool, look, parent,
                record, self.cancelled.is_set,
            )
            record.update(status='ok', output=str(output), metadata_warnings=warning or '')
            JOBS_LOG.parent.mkdir(parents=True, exist_ok=True)
            with JOBS_LOG.open('a', encoding='utf-8') as log:
                log.write(json.dumps(record, ensure_ascii=False) + '\n')
            self.events.put(('result', (source, output, None, crop, rotation, record)))
            self.events.put(('done', [('LUT-Variante gespeichert.',)] if not warning else
                             [('LUT-Variante gespeichert.',), (' · {0} mit Metadatenhinweisen', 1)]))
            ok = True
        except SetupCancelled as exc:
            self.events.put(('done', str(exc)))
        except Exception as exc:
            TechnicalLog(ROOT / 'logs/application.log').write(traceback.format_exc() + '\n')
            self.events.put(('error', str(exc)))
        finally:
            self.events.put(('idle', (ok, None)))

    def launch(self, job, *, upscaler, setup):
        if self.preload_installing or self.closing:
            return
        ready = setup.ready()
        downloads = {} if ready else setup.remaining_downloads()
        if self.preload_download_paths.intersection(downloads):
            messagebox.showinfo(translate('Modelldownloads'),
                                translate('Dateien für dieses Verfahren werden bereits vorab geladen.'),
                                parent=self.window)
            return
        setup_runtime = not ready and setup.runtime_needs_setup()
        if (setup_runtime or any(downloads.values())) and not self.approve_setup(setup, upscaler, downloads, setup_runtime):
            return
        if self.preload_installing or self.closing:
            return
        self.save_settings()
        self.start_worker('run' if ready else 'run_setup', self.work, setup.method,
                          setup.faces, job, upscaler, downloads, setup.colorizer_method)

    def start_worker(self, action, target, *args):
        self.action = action
        self.saved_during_job = False
        self.stay_on_input = False
        self.cancelled.clear()
        self.stop_after.clear()
        self.progress_bar.set(None)
        self.elapsed.set('')
        self.device.set('')
        status = {'lut': 'LUT wird angewendet …', 'comparison': 'Vergleich wird gespeichert …',
                  'export': 'Bild wird exportiert …'}
        self.status.set_message(status.get(action, 'Modelldateien werden geprüft …'))
        self.busy(True)
        Thread(target=target, args=args, daemon=True).start()

    def busy(self, value):
        for control in self.controls:
            set_control_state(control, 'disabled' if value else 'normal')
        self.update_output_controls()
        self.size_widget.configure(state='disabled' if value else 'readonly')
        self.update_microsoft_colorization()
        self.upscale_options.configure(state='disabled' if value or self.size_choice() == NO_RESCALE else 'normal')
        self.format_widget.configure(state='disabled' if value else 'readonly')
        ui.action(self.start_button, "danger" if value else "start")
        self.start_button.configure(
            text=translate('Abbrechen') if value else 'Start',
            state='disabled' if (self.cancelled.is_set() if value else self.preload_installing) else 'normal',
        )
        if not value:
            self.update_dimensions()
        self.stop_button.configure(text=self.stop_label(), state='disabled')
        self.update_seed()
        self.navigation()

    def stop_label(self):
        return translate('Nach Variante stoppen') if self.current_method not in NO_PROMPT and self.variant_count > 1 else translate('Nach Bild stoppen')

    def begin_result(self, more_results):
        # Decide the click and the transition to the final result under the same lock.
        with self.stop_lock:
            if self.stop_after.is_set() or self.cancelled.is_set():
                return False
            self.more_results = more_results
            return True

    def stop(self):
        with self.stop_lock:
            if not self.more_results or self.cancelled.is_set():
                return
            self.stop_after.set()
        self.stop_button.configure(text=translate('Stopp vorgemerkt'), state='disabled')

    def notify_setup(self, text):
        self.events.put(('progress', None))
        self.events.put(('status', text))

    def show_transfer(self, name, current, total, phase):
        self.events.put(('transfer', (name, current, total, phase)))

    @contextmanager
    def gpu_turn(self, cancel, notify, *, assistant=False):
        if self.active_compute != NVIDIA:
            yield
            return
        if not self.gpu_lock.acquire(blocking=False):
            waiting = ('Warte auf die laufende Bildberechnung …' if assistant
                       else 'Warte auf die Antwort der Prompt-Assistenz …')
            notify(translate(waiting))
            while not self.gpu_lock.acquire(timeout=.1):
                if cancel.is_set():
                    raise SetupCancelled(translate('Abgebrochen'))
        try:
            if cancel.is_set():
                raise SetupCancelled(translate('Abgebrochen'))
            if assistant and self.active_compute == NVIDIA:
                self.backend.close()
            yield
        finally:
            self.gpu_lock.release()

    def work(self, method, faces, job, upscaler, downloads, colorization=None):
        upscaler = resolve_upscaler(method, upscaler)
        finished = False
        retry_on_cpu = None
        resources = ExitStack()
        backend_in_use = False

        def status(text):
            self.events.put(('status', text))

        try:
            setup = Setup(ROOT, notify=self.notify_setup, transfer=self.show_transfer,
                          cancelled=self.cancelled.is_set, method=method, faces=faces,
                          upscaler=upscaler, compute=self.active_compute, download_limits=downloads,
                          confirm_download=self.confirm_additional_download, colorization=colorization)
            paths = setup.ensure()
            if self.cancelled.is_set():
                raise SetupCancelled(translate('Bearbeitung abgebrochen.'))
            if paths is not None:
                resources.enter_context(self.gpu_turn(self.cancelled, status))
                backend_in_use = True
                if self.verified_compute != setup.compute:
                    setup.verify_compute(paths[0])
                    self.verified_compute = setup.compute
            self.events.put(('begin', None))
            if self.stop_after.is_set() or self.cancelled.is_set():
                self.events.put(('done', (('Vor dem ersten Bild beendet.',),)))
                return
            (sources, folder, output_format, prompt, fixed_seed, variants, scratches, size_choice,
             crops, rotations, second_image, second_rotation, second_crop, look) = job
            exiftool = None if output_format == 'PNG' else exiftool_executable(ROOT)
            client, definitions, models, device, colorizer = None, {}, {}, 'CPU', None
            if uses_comfy(method, upscaler):
                server = self.backend.start(paths, status, self.cancelled.is_set, method=method, upscaler=upscaler)
                client = Client(server, ROOT)
                device = client.device() or COMPUTE_DEVICES[self.active_compute]
                if self.active_compute == AMD and device.startswith('CUDA '):
                    device = device.replace('CUDA ', 'ROCm ', 1)
                definitions = client.json('/object_info')
                models = select_models(definitions, method, upscaler)
            if setup.colorizer_method is not None:
                status(translate('Modell wird geladen …'))
                if setup.color_runtime_path is not None and str(setup.color_runtime_path) not in sys.path:
                    sys.path.insert(0, str(setup.color_runtime_path))
                colorizer = Colorizer(setup.colorizer_path, method=setup.colorizer_method)
                models['colorizer'] = colorizer.model_name
            device_label = processing_device(method, device, setup.colorizer_method)
            self.events.put(('device', device_label))
            device = translate(*device_label)
            completed, errors, warnings = 0, 0, 0
            random_source = secrets.SystemRandom()
            for index, source in enumerate(sources, 1):
                crop = crops.get(source)
                rotation = rotations.get(source, 0)
                if self.stop_after.is_set() or self.cancelled.is_set():
                    break
                if method in NO_PROMPT:
                    seeds = [None]
                elif fixed_seed is not None:
                    seeds = ((fixed_seed + offset) % (MAX_SEED + 1) for offset in range(variants))
                else:
                    seeds = random_source.sample(range(2**63 - 1), variants)
                staged_id = secrets.token_hex(16)
                for variant, seed in enumerate(seeds, 1):
                    if not self.begin_result(index < len(sources) or variant < variants):
                        break
                    prefix = translate('Bild {0}/{1}', index, len(sources))
                    if variants > 1:
                        prefix += translate(' · Variante {0}/{1}', variant, variants)
                    started = time.monotonic()
                    self.events.put(('image_started', started))
                    record = dict(source=str(source), seed=seed, method=METHODS[method], models=models, prompt=prompt,
                                  device=device, variant=variant, variants=variants,
                                  format=output_format, utc=datetime.now(timezone.utc).isoformat(), workflow=method)
                    try:
                        output, warning = restore(
                            client, models, source, folder, output_format, exiftool, prompt, seed,
                            lambda text: status(f'{prefix} · {text}'),
                            self.cancelled.is_set, record,
                            progress=lambda value: self.events.put(('progress', value)),
                            method=method, scratches=scratches, faces=faces,
                            staged_id=staged_id,
                            size_choice=size_choice, upscaler=upscaler, definitions=definitions, colorizer=colorizer,
                            source_crop=crop, source_rotation=rotation, second_image=second_image,
                            second_rotation=second_rotation, second_crop=second_crop, look=look,
                            colorization=setup.colorizer_method,
                        )
                        record.update(status='ok', output=str(output), metadata_warnings=warning or '')
                        completed += 1
                        warnings += int(bool(warning))
                        self.events.put(('result', (source, output, seed, crop, rotation, record)))
                    except SetupCancelled:
                        record.update(status='cancelled')
                        raise
                    except Exception as exc:
                        errors += 1
                        record.update(status='error', error=str(exc))
                        self.events.put(('file_error', f'{source.name} · {prefix} · {exc}'))
                    finally:
                        record['seconds'] = round(time.monotonic() - started, 2)
                        JOBS_LOG.parent.mkdir(parents=True, exist_ok=True)
                        with JOBS_LOG.open('a', encoding='utf-8') as log:
                            log.write(json.dumps(record, ensure_ascii=False) + '\n')
            summary = [('1 Ergebnis gespeichert',)] if completed == 1 else [('{0} Ergebnisse gespeichert', completed)]
            if errors:
                summary.append((' · {0} fehlgeschlagen', errors))
            if warnings:
                summary.append((' · {0} mit Metadatenhinweisen', warnings))
            if self.cancelled.is_set():
                summary.append((' · abgebrochen',))
            elif self.stop_after.is_set():
                summary.append((' · gestoppt',))
            finished = completed > 0 and errors == 0 and not self.stop_after.is_set() and not self.cancelled.is_set()
            self.events.put(('done', summary))
        except SetupCancelled as exc:
            self.events.put(('done', str(exc)))
        except Exception as exc:
            TechnicalLog(ROOT / 'logs/application.log').write(traceback.format_exc() + '\n')
            if (method != QWEN2509_NUNCHAKU and self.active_compute != CPU
                    and (UNIX_RUNTIME or self.active_compute == NVIDIA)
                    and isinstance(exc, (ComputeUnavailable, BackendStartError))):
                retry_on_cpu = (str(exc), job, upscaler)
            else:
                self.events.put(('error', str(exc)))
        finally:
            with self.stop_lock:
                self.more_results = False
            try:
                if backend_in_use and self.cancelled.is_set():
                    self.backend.close()
            finally:
                resources.close()
                self.events.put(('idle', (finished, retry_on_cpu)))

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind.startswith('preload_'):
                    self.preload_event(kind, value)
                elif kind == 'status' and not self.cancelled.is_set():
                    self.status.set(value)
                elif kind == 'transfer' and not self.cancelled.is_set():
                    name, current, total, phase = value
                    self.progress_bar.set(100 * current / total)
                    self.status.set(f'{phase} · {current / 1e9:.2f} / {total / 1e9:.2f} GB · {name}')
                elif kind == 'approve_download':
                    name, amount, answer = value
                    accepted = not self.cancelled.is_set() and not self.closing and download_view.confirm(
                        self.window, [(name, amount)], self.language)
                    answer.put(accepted)
                elif kind == 'begin':
                    self.action = 'run'
                    self.progress_bar.set(None)
                elif kind == 'progress':
                    self.progress_bar.set(value)
                elif kind == 'device':
                    self.device.set_message(*value)
                elif kind == 'image_started':
                    self.image_started = value
                    if self.action == 'run' and not self.stop_after.is_set():
                        enabled = self.more_results and not self.cancelled.is_set()
                        self.stop_button.configure(state='normal' if enabled else 'disabled')
                elif kind == 'copy_saved':
                    self.config['export_profile'], self.config['export_folder'] = value
                elif kind == 'result':
                    self.progress_bar.set(100)
                    self.update_elapsed()
                    self.image_started = None
                    source, output, seed, crop, rotation, record = value
                    self.saved_during_job = True
                    self.result_records[output] = record
                    if seed is not None:
                        self.seed = seed
                    follow_latest = not self.stay_on_input and (
                        self.action == 'lut' or self.index < 0 or self.index == len(self.results) - 1
                    )
                    self.results.append((source, output, crop, rotation))
                    if follow_latest:
                        self.index = len(self.results) - 1
                        self.show_result()
                    else:
                        self.navigation()
                    self.update_seed()
                elif kind in ('error', 'file_error', 'done'):
                    self.update_elapsed()
                    self.image_started = None
                    if self.progress_bar.value is None or kind in ('error', 'file_error'):
                        self.progress_bar.set(0)
                    if kind == 'done' and not isinstance(value, str):
                        self.status.set_messages(*value)
                        value = self.status.get()
                    else:
                        self.status.set(value)
                    if kind == 'file_error':
                        self.last_file_error = value
                    elif kind == 'error' and not self.closing:
                        messagebox.showerror(APP_NAME, value, parent=self.window)
                    elif kind == 'done' and getattr(self, 'last_file_error', None) and not self.closing:
                        messagebox.showwarning(translate('Bearbeitung mit Fehlern'),
                                               value + '\n\n' + self.last_file_error + translate('\n\nDetails in history/jobs.jsonl.'),
                                               parent=self.window)
                elif kind == 'idle':
                    finished, retry_on_cpu = value
                    if self.saved_during_job:
                        self.look_controls.enabled.set(False)
                    self.action = None
                    self.last_file_error = None
                    self.busy(False)
                    if self.closing:
                        continue
                    self.save_settings()
                    if retry_on_cpu and not self.cancelled.is_set() and not self.stop_after.is_set():
                        reason, job, upscaler = retry_on_cpu
                        if self.offer_cpu_fallback(reason):
                            setup = self.setup_for_job(upscaler)
                            if setup is not None:
                                self.launch(job, upscaler=upscaler, setup=setup)
                    if finished and not self.cancelled.is_set():
                        self.play_ready_sound()
        except Empty:
            pass
        self.install_pending_preloads()
        if self.closing and not self.action and self.preload_cancelled is None and not self.assistant_working():
            self.finish_close()
            return
        self.update_elapsed()
        self.window.after(75, self.poll)

    def play_ready_sound(self):
        if sys.platform == 'win32':
            try:
                import winsound
                winsound.PlaySound(
                    str(ROOT / 'assets' / 'ready.wav'),
                    winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                )
                return
            except (ImportError, OSError, RuntimeError):
                pass
        self.window.bell()

    def update_elapsed(self):
        if self.image_started is not None:
            minutes, seconds = divmod(int(time.monotonic() - self.image_started), 60)
            self.elapsed.set_message('Laufzeit {0:02d}:{1:02d}', minutes, seconds)

    def browse_results(self, event, step):
        if isinstance(event.widget, (tk.Text, tk.Entry, ttk.Entry, ttk.Combobox, tk.Spinbox, ttk.Spinbox)):
            return
        self.move(step)
        return 'break'

    def move(self, step):
        next_index = self.index + step
        if self.index >= 0 and 0 <= next_index < len(self.results):
            self.index = next_index
            self.show_result()

    def show_original(self):
        if self.index >= 0:
            self.preview_source = self.results[self.index][0]
            self.refresh_input_preview(look=self.look_controls.kept_look)

    def switch_preview(self):
        if self.index >= 0:
            self.stay_on_input = True
            self.show_original()
        elif self.results:
            self.stay_on_input = False
            self.index = self.last_result_index
            self.show_result()

    def reuse_result(self):
        if self.action is None and 0 <= self.index < len(self.results):
            self.pick_sources(self.results[self.index][1], remember_input=False)

    def show_result(self, *, reset_divider=False):
        self.last_result_index = self.index
        self.look_controls.clear(reset_armed=not self.action)
        source, output, crop, rotation = self.results[self.index]
        before = None
        after = None
        try:
            before = self.preview_images.read(source, crop=crop, rotation=rotation)
            after = self.preview_images.read(output)
        except (OSError, ValueError) as exc:
            self.caption.set_message('{0} · Vorschau nicht verfügbar', output.name)
            self.status.set_message('Vorschau: {0}', exc)
        else:
            self.caption.set(f'{output.name} · {after.width} × {after.height} px')
        view_key = (source, crop, rotation) if before is not None and after is not None else None
        self.compare.show(before, after, reset_divider=reset_divider, view_key=view_key)
        self.navigation()

    def navigation(self):
        showing_result = self.index >= 0
        position = translate('Ergebnis {0}/{1}', self.index + 1, len(self.results)) if showing_result else ''
        self.result_position.set(position)
        self.preview_switch.configure(text=translate('Eingabe' if showing_result else 'Ergebnisse'),
                                      state='normal' if self.results else 'disabled')
        if showing_result and not self.result_counter.winfo_manager():
            self.result_counter.pack(side='left', before=self.reuse_result_button, padx=(self.px(ui.GAP_LABEL), 0))
        elif not showing_result:
            self.result_counter.pack_forget()
        self.prev_button.configure(state='normal' if self.index > 0 else 'disabled')
        self.next_button.configure(state='normal' if showing_result and self.index + 1 < len(self.results)
                                   else 'disabled')
        can_reuse = self.action is None and showing_result
        self.reuse_result_button.configure(state='normal' if can_reuse else 'disabled')
        self.copy_button.configure(state='normal' if can_reuse else 'disabled')
        self.clear_history_button.configure(state='normal' if not self.action and JOBS_LOG.is_file() else 'disabled')
        self.crop_button.configure(
            state='normal' if self.sources and not self.action else 'disabled',
            style='Input.Primary.TButton' if self.crops else 'Input.TButton',
        )
        self.rotate_button.configure(state='normal' if self.sources and not self.action else 'disabled')
        self.update_second_image()
        self.look_controls.update_image(self.compare.before_image is not None,
                                        self.compare.after_image is not None, showing_result=showing_result,
                                        busy=bool(self.action))

    def refresh_format_menu(self):
        self.format_widget.configure(values=[translate(key) for key in FORMATS])
        self.format_widget.set(translate(self.output_format.get()))

    def select_output_format(self, event):
        self.output_format.set(tuple(FORMATS)[self.format_widget.current()])

    def change_language(self, language):
        if language == self.language or self.action or self.closing:
            return
        preset, size = self.preset_key(), self.size_choice()
        self.upscale_hints.hide()
        self.language = configure_language(language)
        self.language_button.configure(text=LANGUAGE_LABELS[self.language])
        for widget, label in self.labels.items():
            widget.configure(text=translate(label))
        for index, compute in enumerate(COMPUTE_DEVICES):
            self.compute_menu.entryconfigure(index, label=compute_label(compute))
        for index, (label, _) in enumerate(ROTATION_CHOICES):
            self.rotation_menu.entryconfigure(index, label=translate(label))
            self.second_rotation_menu.entryconfigure(index, label=translate(label))
        self.refresh_format_menu()
        self.prompt_menu.set_language(self.language)
        self.look_controls.localize()
        self.update_compute_label()
        self.update_preload_button()
        if self.preload_progress is not None:
            self.preload_progress.localize()
        self.method_ids = self.available_method_ids()
        self.method.set(translate(METHODS[self.current_method]))
        self.refresh_method_menu()
        self.refresh_upscale_menu()
        self.refresh_processing_menu()
        self.refresh_preset_names()
        self.preset.set(self.preset_labels.get(preset, translate(preset)))
        self.size_ids = {translate(choice): choice for choice in SIZE_CHOICES}
        self.size.set(translate(size))
        self.inactive_upscaler.set(translate('Aus'))
        self.update_size_controls()
        self.update_seed()
        self.navigation()
        self.fit_compare_headings()
        self.window.after_idle(self.fit_result_navigation)
        self.schedule_window_minimum()
        for label in (self.status, self.caption, self.elapsed, self.device):
            label.refresh()
        self.compare.schedule()
        help_dialog = getattr(self, 'controls_help', None)
        if help_dialog is not None and help_dialog.winfo_exists():
            help_dialog.event_generate('<<LanguageChanged>>')
        self.save_settings()

    def close(self):
        if self.closing:
            return
        if self.action or self.preload_cancelled is not None:
            question = ('Laufende Aufträge beenden und das Fenster schließen?' if self.action and self.preload_cancelled
                        else 'Laufenden Auftrag beenden und das Fenster schließen?')
            if not messagebox.askyesno(APP_NAME, translate(question),
                                       parent=self.window, language=self.language, action=('Beenden und schließen', 'Stop and close')):
                return
        self.closing = True
        if self.assistant is not None and self.assistant.winfo_exists():
            self.assistant.close()
        if self.action:
            self.cancelled.set()
        if self.preload_cancelled is not None:
            self.cancel_preload()
        if self.action or self.preload_cancelled is not None or self.assistant_working():
            self.status.set_message('Programm wird beendet …')
            return
        self.finish_close()

    def finish_close(self):
        try:
            if not self.restart_requested:
                self.save_settings()
        finally:
            self.backend.close()
            self.destroy_window()

    def destroy_window(self):
        # Cancel Tcl timers and let each widget dispose of its own callbacks.
        for job in self.window.tk.splitlist(self.window.tk.call('after', 'info')):
            self.window.tk.call('after', 'cancel', job)
        self.window.destroy()


def create_window():
    windows_dpi.enable_dpi()
    window = tk.Tk()
    if sys.platform.startswith("linux"):
        window.withdraw()
        window.update_idletasks()
        window.attributes("-alpha", 0.0)
    if sys.platform == 'win32':
        # Setting the icon can create the native frame immediately.
        window.withdraw()
        try:
            icon_path = str(ROOT / 'assets/restorenate.ico')
            window._window_icon_path = icon_path
            window.iconbitmap(default=icon_path)
            window.iconbitmap(icon_path)
        except tk.TclError as exc:
            TechnicalLog(ROOT / 'logs/application.log').write(f'Programmsymbol konnte nicht geladen werden: {exc}\n')
    elif window.tk.call('tk', 'windowingsystem') == 'x11':
        with Image.open(ROOT / 'assets/restorenate.ico') as source:
            window._program_icon = ImageTk.PhotoImage(source, master=window)
        window.iconphoto(True, window._program_icon)
    return window


def run_gui():
    if sys.platform == 'win32':
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f'{APP_NAME}.Desktop')
    (ROOT / 'logs').mkdir(exist_ok=True)
    with (ROOT / 'logs/application.lock').open('a+b') as lock:
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            configure_language(read_settings().get('language'))
            window = create_window()
            window.withdraw()
            messagebox.showinfo(APP_NAME, translate('Dieses portable Programmfenster läuft bereits.'), parent=window)
            window.destroy()
            return
        prepare_technical_logs(ROOT / 'logs')
        while run_window():
            pass


def run_window():
    window = create_window()
    app = Application(window)
    if sys.platform == 'win32':
        window.update_idletasks()
        suppress_transition = set_window_transitions_disabled(window, True)
        # Windows completes the native client sizing after the frame is mapped.
        window.attributes('-alpha', 0.0)
        window.deiconify()
        window.update()
        if not window.tk.call('info', 'commands', str(window)):
            return app.restart_requested  # The user closed the window while Tk was processing startup events.
        ui.fit_initial_position(window)
        window.attributes('-alpha', 1.0)
        if suppress_transition:
            window.after(150, set_window_transitions_disabled, window, False)
    if sys.platform.startswith("linux"):
        window.update_idletasks()
        window.deiconify()
        window.update()
        if window.tk.call("info", "commands", str(window)):
            if not window.winfo_viewable():
                window.wait_visibility()
            painted = tk.BooleanVar(master=window)
            window.after_idle(lambda: window.after(32, painted.set, True))
            window.wait_variable(painted)
            window.update_idletasks()
            window.attributes("-alpha", 1.0)
    window.mainloop()
    return app.restart_requested


if __name__ == '__main__':
    run_gui()
