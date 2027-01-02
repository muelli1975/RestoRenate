"""Select portable model downloads before starting a restoration."""
import ui_standard as ui
from dialog_buttons import DialogButton
import download_view
from progress_text import ProgressText
import tkinter as tk
import webbrowser
from tkinter import ttk

from assistant_backend import AssistantPreload, MODELS as ASSISTANT_MODELS
from language import translate
from model_hints import pointer_work_area
from methods import (BUNDLED_UPSCALERS, MODEL_PAGES, FIRERED_BASE, FIRERED_LIGHTNING, LANCZOS, LICENSES, METHODS, MICROSOFT,
                     QWEN2509_BASE, QWEN2509_LIGHTNING_4, QWEN2509_NUNCHAKU,
                     QWEN2511_BASE, QWEN2511_LIGHTNING_4, UPSCALE_LICENSES, UPSCALERS, UPSCALING, KANDINSKY,
                     available_methods)
from portable_setup import CPU, NVIDIA, Setup, compute_label, contained, file_size
from progress_track import ProgressTrack
from theme import APP_BG, BORDER, GOLD, MUTED, PANEL_BG, TEXT, checkbox


LIGHTNING_MODELS = {
    QWEN2509_LIGHTNING_4: (QWEN2509_BASE, 'Lightning-LoRA · 4 Schritte'),
    QWEN2511_LIGHTNING_4: (QWEN2511_BASE, 'Lightning-LoRA · 4 Schritte'),
    FIRERED_LIGHTNING: (FIRERED_BASE, 'Lightning-LoRA · 8 Schritte'),
}
OPTION_SPACING = (0, 5)
OPTION_INDENT = 18


def preload_requests(methods, upscalers, *, faces=False):
    requests = [(method, method == MICROSOFT and faces, LANCZOS)
                for method in dict.fromkeys(methods) if method != UPSCALING]
    requests.extend((UPSCALING, False, upscaler)
                    for upscaler in dict.fromkeys(upscalers) if upscaler != LANCZOS)
    return tuple(requests)


def available_preload_methods(compute, supports_nunchaku):
    return tuple(method for method in available_methods(compute == NVIDIA and supports_nunchaku, cpu=compute == CPU)
                 if method != UPSCALING)


def preload_label(method, upscaler):
    return upscaler if method == UPSCALING else translate(METHODS[method])


def format_download_size(size):
    if size < 1000:
        return translate('{0} Byte', size)
    if size < 1e6:
        return f'{size / 1e3:.1f} kB'
    return f'{size / 1e6:.1f} MB' if size < 1e9 else f'{size / 1e9:.1f} GB'


def models_present(root, models):
    """The list reports presence. Setup verifies contents before use."""
    return bool(models) and all(file_size(contained(root, spec['path'])) == spec['size']
                                for spec in models)


class PreloadDialog(tk.Toplevel):
    def __init__(self, parent, root, compute, supports_nunchaku, assistant_device=None):
        super().__init__(parent)
        self.withdraw()
        from titlebar import set_program_icon
        set_program_icon(self)
        download_view.refresh_download_caption(self)
        self.transient(parent)
        self.title(translate('Modelle vorab laden …'))
        self.configure(bg=APP_BG)
        self.resizable(False, False)
        self.result = None
        self.root = root
        self.compute = compute
        self.downloads = {}
        self.methods = {}
        self.lightning = {}
        self.upscalers = {}
        self.assistants = {}
        self.installed_bundled = set()

        viewport = tk.Frame(self, bg=APP_BG)
        viewport.pack(fill='both', expand=True, padx=ui.INSET, pady=(ui.INSET, 0))
        self.list_canvas = canvas = tk.Canvas(viewport, bg=APP_BG, highlightthickness=0, bd=0)
        canvas.pack(side='left', fill='both', expand=True)
        options = tk.Frame(canvas, bg=APP_BG)
        canvas.create_window(0, 0, window=options, anchor='nw')
        left = tk.Frame(options, bg=PANEL_BG, padx=ui.INSET, pady=ui.GAP_CONTROL)
        right = self.upscaler_panel = tk.Frame(options, bg=PANEL_BG, padx=ui.INSET, pady=ui.GAP_CONTROL)
        left.grid(row=0, column=0, padx=(0, ui.GAP_CONTROL), sticky='nsew')
        right.grid(row=0, column=1, sticky='nsew')
        ttk.Label(left, text=translate('Verfahren'), background=PANEL_BG).pack(anchor='w', pady=(0, ui.GAP_LABEL))
        ttk.Label(right, text='Upscaler', background=PANEL_BG).pack(anchor='w', pady=(0, ui.GAP_LABEL))

        methods = available_preload_methods(compute, supports_nunchaku)
        grouped_bases = {base for base, _ in LIGHTNING_MODELS.values()}
        for method in methods:
            if method in LIGHTNING_MODELS:
                base, label = LIGHTNING_MODELS[method]
                base_option = self.option(left, translate(METHODS[base]), translate(LICENSES[base]),
                                          request=(base, False, LANCZOS),
                                          command=lambda method=method: self.update_lightning(method, base_changed=True))
                lora_option = self.option(left, translate(label), '', indent=OPTION_INDENT,
                                          request=(method, False, LANCZOS), base=(base, False, LANCZOS),
                                          command=lambda method=method: self.update_lightning(method))
                self.lightning[method] = base_option, lora_option
                self.methods[base] = base_option
                continue
            if method in grouped_bases:
                continue
            license_label = translate(LICENSES[method])
            label = translate(METHODS[method])
            if method == QWEN2509_NUNCHAKU:
                label = translate('{0} · Lightning integriert', label)
            request = (method, False, LANCZOS)
            self.methods[method] = self.option(
                left, label, license_label, request=request,
                command=self.update_microsoft if method == MICROSOFT else None,
            )
            if method == MICROSOFT:
                self.faces = self.option(
                    left, translate('Gesichter verbessern'), translate('iBUG · nicht kommerziell'),
                    request=(method, True, LANCZOS), base=request,
                    indent=OPTION_INDENT, command=self.select_faces,
                )
        for upscaler in UPSCALERS:
            if upscaler == KANDINSKY and compute != NVIDIA:
                continue
            if upscaler != LANCZOS:
                self.upscalers[upscaler] = self.option(right, upscaler, translate(UPSCALE_LICENSES[upscaler]),
                                                       request=(UPSCALING, False, upscaler), spacing=(0, 2))

        if assistant_device:
            ttk.Label(right, text=translate('Prompt-Assistenz'), background=PANEL_BG).pack(anchor='w', pady=(ui.GAP_CONTROL, ui.GAP_LABEL))
            for key, name in ASSISTANT_MODELS.items():
                request = AssistantPreload(key, assistant_device)
                self.assistants[request] = self.option(right, name, 'Apache 2.0', request=request,
                                                       spacing=(0, 2))
            ttk.Label(right, text=translate('Gemeinsame Laufzeit · {0}', assistant_device),
                      background=PANEL_BG, foreground=MUTED).pack(anchor='w')

        footer = tk.Frame(self, bg=APP_BG, padx=ui.INSET, pady=ui.GAP_CONTROL)
        footer.pack(side='bottom', fill='x', before=viewport)
        language = 'en' if translate('Abbrechen') == 'Cancel' else 'de'
        self.download_list = download_view.PreloadDownloadList(footer, language)
        self.download_list.pack(fill='x', pady=(0, ui.GAP_LABEL))
        self.total = tk.StringVar(self)
        tk.Label(footer, textvariable=self.total, bg=APP_BG, fg=MUTED).pack(anchor='w', pady=(0, ui.GAP_CONTROL))
        self.runtime_status = tk.StringVar(self)
        tk.Label(footer, textvariable=self.runtime_status, bg=APP_BG, fg=MUTED).pack(anchor='w', pady=(0, ui.GAP_CONTROL))
        actions = tk.Frame(footer, bg=APP_BG)
        actions.pack(fill='x')
        DialogButton(actions, text=translate('Alle auswählen'),
                   command=lambda: self.select_all(True)).pack(side='left')
        DialogButton(actions, text=translate('Auswahl leeren'),
                   command=lambda: self.select_all(False)).pack(side='left', padx=ui.HALF_CONTROL)
        cancel = DialogButton(actions, text=translate('Abbrechen'), command=self.destroy)
        self.submit = DialogButton(actions, text=translate('Vorab laden'), style='Primary.TButton', command=self.apply)
        self.submit.pack(side='right')
        cancel.pack(side='right', padx=ui.HALF_CONTROL)
        self.bind('<Escape>', lambda event: self.destroy())
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.update_total()
        self.update_idletasks()
        cx = parent.winfo_rootx() + parent.winfo_width() // 2
        cy = parent.winfo_rooty() + parent.winfo_height() // 2
        _, top, _, bottom = pointer_work_area(self, cx, cy)
        width, height = options.winfo_reqwidth(), options.winfo_reqheight()
        # Keep the native frame and a small gap above the taskbar. Only
        # the scrollable catalogue may shrink, never the action buttons.
        reserve = max(64, ui.logical_px(self, 48))
        if self.tk.call('tk', 'windowingsystem') == 'win32':
            reserve += ui.logical_px(self, ui.GAP_CONTROL)
        max_client = bottom - top - reserve
        limit = max(1, max_client - footer.winfo_reqheight() - ui.INSET)
        canvas.configure(width=width, height=min(height, limit), scrollregion=(0, 0, width, height))
        bar = ttk.Scrollbar(viewport, orient='vertical', command=canvas.yview)
        bar.pack(side='right', fill='y')
        canvas.configure(yscrollcommand=bar.set, yscrollincrement=1)
        self.bind('<MouseWheel>', lambda e: canvas.yview_scroll(-50 if e.delta > 0 else 50, 'units'))
        if self.tk.call('tk', 'windowingsystem') == 'x11':
            self.bind('<Button-4>', lambda _: canvas.yview_scroll(-50, 'units'))
            self.bind('<Button-5>', lambda _: canvas.yview_scroll(50, 'units'))
        self.download_list.share_space(canvas, bar, limit)
        self.update_idletasks()
        # Font and scrollbar layout can change the footer's requested height.
        # Reconcile the complete layout before the first visible frame.
        excess = self.winfo_reqheight() - max_client
        if excess > 0 and self.tk.call('tk', 'windowingsystem') == 'win32':
            budget = max(1, self.download_list.catalog_budget - excess)
            self.download_list.share_space(canvas, bar, budget)
            self.update_idletasks()
        # A withdrawn Tk window may still report its provisional canvas size.
        # Size and position must refer to the same fully laid-out client area.
        size = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f'{size[0]}x{size[1]}')
        ui.place_dialog(self, 'preload', size)
        download_view.show_preload(self)

    def option(self, parent, label, license_label, *, request, base=None, indent=0, command=None, spacing=OPTION_SPACING):
        row = tk.Frame(parent, bg=PANEL_BG)
        row.pack(fill='x', padx=(indent, 0), pady=spacing)
        files, _, _ = self.download_plan(request)
        base_files = {spec['path'] for spec in self.download_plan(base)[0]} if base else set()
        models = [spec for spec in files
                  if spec['path'] not in base_files and not spec['path'].endswith('.whl')]
        value = tk.BooleanVar(self, models_present(self.root, models))
        if not isinstance(request, AssistantPreload) and request[0] == UPSCALING and request[2] in BUNDLED_UPSCALERS and value.get():
            self.installed_bundled.add(request[2])
            control = checkbox(row, label, value, command or self.update_total,
                               state='disabled', text_color_disabled=TEXT)
        else:
            control = checkbox(row, label, value, command or self.update_total)
        control.pack(side='left')
        if license_label:
            note = tk.Label(row, text=license_label, bg=PANEL_BG, fg=MUTED, padx=6)
            note.pack(side='right')
            if isinstance(request, AssistantPreload):
                url = {'qwen': 'https://huggingface.co/Qwen/Qwen3.5-4B',
                       'gemma': 'https://huggingface.co/google/gemma-4-E4B-it-qat-q4_0-gguf'}[request.key]
            else:
                method, faces, upscaler = request
                url = ('https://dlib.net/face_landmark_detection.py.html' if faces else
                       MODEL_PAGES[upscaler if method == UPSCALING else method])
            note.configure(cursor='hand2')
            note.bind('<Button-1>', lambda _, url=url: webbrowser.open(url))
        return value

    def download_plan(self, request):
        if request in self.downloads:
            return self.downloads[request]
        if isinstance(request, AssistantPreload):
            files = request.files()
            plan = files[:1], Setup(self.root).remaining_downloads(files), None
        else:
            method, faces, upscaler = request
            setup = Setup(self.root, method=method, faces=faces, upscaler=upscaler, compute=self.compute)
            pending = setup.remaining_downloads()
            runtime = ((setup.runtime['path'] if setup.runtime else None, not setup.runtime_needs_setup())
                       if setup.comfy else None)
            plan = setup.models, pending, runtime
        self.downloads[request] = plan
        return plan

    def update_microsoft(self):
        if not self.methods[MICROSOFT].get():
            self.faces.set(False)
        self.update_total()

    def select_faces(self):
        if self.faces.get():
            self.methods[MICROSOFT].set(True)
        self.update_total()

    def update_lightning(self, method, *, base_changed=False):
        base_option, lora_option = self.lightning[method]
        if base_changed and not base_option.get():
            lora_option.set(False)
        elif lora_option.get():
            base_option.set(True)
        self.update_total()

    def select_all(self, selected):
        loras = [lora for _, lora in self.lightning.values()]
        for value in (*self.methods.values(), *loras, self.faces, *self.assistants.values()):
            value.set(selected)
        for name, value in self.upscalers.items():
            if name not in self.installed_bundled:
                value.set(selected)
        self.update_total()

    def selection(self):
        lightning = {LIGHTNING_MODELS[method][0]: method
                     for method, (base, lora) in self.lightning.items() if base.get() and lora.get()}
        methods = [method for method, value in self.methods.items() if value.get() and method not in lightning]
        methods.extend(lightning.values())
        images = preload_requests(methods,
                                (upscaler for upscaler, value in self.upscalers.items() if value.get() and upscaler not in self.installed_bundled),
                                faces=self.faces.get())
        return images + tuple(request for request, value in self.assistants.items() if value.get())

    def update_total(self):
        requests = self.selection()
        remaining = {}
        runtime = None
        for request in requests:
            _, pending, info = self.download_plan(request)
            remaining.update(pending)
            if info is not None and (runtime is None or not info[1]):
                runtime = info
        self.quoted_downloads = remaining
        runtime_status = ''
        if runtime is not None:
            path, ready = runtime
            if ready:
                runtime_status = 'ComfyUI · bereits eingerichtet'
            elif path is None:
                runtime_status = 'ComfyUI · Python-Pakete werden eingerichtet'
            elif remaining.get(path, 0):
                runtime_status = 'ComfyUI · wird mitgeladen'
            else:
                runtime_status = 'ComfyUI · wird eingerichtet'
        self.runtime_status.set(translate(runtime_status))
        remaining_bytes = sum(remaining.values())
        transfer = (translate('Noch etwa {0} Download', format_download_size(remaining_bytes)) if remaining_bytes
                    else translate('Keine Downloads erforderlich'))
        if not requests:
            transfer = translate('Keine Downloads erforderlich' if self.installed_bundled else 'Keine Auswahl')
        elif runtime is not None and runtime[0] is None and not runtime[1]:
            transfer = translate('Noch etwa {0} Modelldownload', format_download_size(remaining_bytes)) if remaining_bytes else translate('Keine Modelle herunterzuladen')
        device = (requests[0].device if requests and all(isinstance(r, AssistantPreload) for r in requests)
                  else compute_label(self.compute))
        rows = download_view.component_rows(remaining)
        if runtime is not None and runtime[0] is None and not runtime[1]:
            rows.append(('ComfyUI · Python', None))
        self.download_list.update_rows(rows)
        status = translate('Berechnung: {0}', device)
        if not rows:
            status += ' · ' + translate('Keine Downloads erforderlich' if requests else 'Keine Auswahl')
        self.total.set(status)
        self.submit.configure(state='normal' if requests else 'disabled')

    def apply(self):
        selected = self.selection()
        if selected:
            self.result = selected, self.quoted_downloads
            self.destroy()


class PreloadProgress(tk.Toplevel):
    def __init__(self, parent, cancel, closed):
        super().__init__(parent)
        self.withdraw()
        from titlebar import set_program_icon
        set_program_icon(self)
        self.transient(parent)
        self.configure(bg=APP_BG, padx=14, pady=12)
        self.resizable(False, False)
        self.protocol('WM_DELETE_WINDOW', self.dismiss)
        self.bind('<Escape>', self.dismiss)
        self.active = True
        self.answer = None
        self.closed = closed

        panel = tk.Frame(self, bg=PANEL_BG, padx=ui.INSET, pady=ui.GAP_CONTROL, width=448)
        panel.pack(fill='both', expand=True)
        panel.columnconfigure(0, weight=1, minsize=424)
        self.status = ProgressText(panel, bg=PANEL_BG, fg=TEXT)
        self.status.grid(row=0, column=0, sticky='ew')
        self.progress = ProgressTrack(panel, PANEL_BG, GOLD, BORDER)
        self.progress.grid(row=1, column=0, sticky='ew', pady=ui.HALF_CONTROL)
        self.details = ProgressText(panel, bg=PANEL_BG, fg=MUTED)
        self.details.grid(row=2, column=0, sticky='ew')
        actions = tk.Frame(self, bg=APP_BG)
        actions.pack(fill='x', pady=(ui.GAP_CONTROL, 0))
        self.dismiss_button = DialogButton(actions, command=self.dismiss)
        self.dismiss_button.pack(side='left')
        self.cancel_button = DialogButton(actions, command=cancel)
        self.cancel_button.pack(side='right', padx=(ui.GAP_LABEL, ui.GAP_CONTROL))
        self.approve_button = DialogButton(actions, style='Primary.TButton', command=self.approve)
        self.localize()
        self.update_status(translate('Modelldateien werden geprüft …'))
        self.show()

    def localize(self):
        self.title(translate('Modelldownloads'))
        self.dismiss_button.configure(text=translate('Ausblenden' if self.active else 'Schließen'))
        self.cancel_button.configure(text=translate('Abbrechen'))
        self.approve_button.configure(text=translate('Herunterladen'))

    def update_status(self, text, detail='', percent=None):
        self.status.set_text(text)
        self.details.set_text(detail)
        self.progress.set(percent)

    def ask(self, name, amount, answer):
        self.answer = answer
        self.update_status(translate('Zusätzlicher Download'), f'{name} · {format_download_size(amount)}', 0)
        self.approve_button.pack(side='right', before=self.cancel_button)
        self.show()

    def approve(self):
        if self.answer is not None:
            self.answer.put_nowait(True)
            self.answer = None
        self.approve_button.pack_forget()

    def cancelling(self):
        self.approve_button.pack_forget()
        self.cancel_button.configure(state='disabled')
        self.update_status(translate('Abbruch läuft …'))

    def finish(self, text, detail='', *, success, dismiss_hidden=False):
        self.active = False
        self.answer = None
        if self.state() == 'withdrawn' and dismiss_hidden:
            self.dismiss()
            return
        self.cancel_button.pack_forget()
        self.approve_button.pack_forget()
        self.dismiss_button.pack_forget()
        self.dismiss_button.pack(side='right')
        self.dismiss_button.configure(text=translate('Schließen'))
        self.update_status(text, detail, 100 if success else 0)

    def dismiss(self, _event=None):
        if self.active:
            self.withdraw()
        else:
            self.destroy()
            self.closed()

    def show(self):
        if self.state() == 'withdrawn':
            ui.place_dialog(self, 'downloads')
        self.deiconify()
        self.lift()


def choose_preloads(parent, root, compute, supports_nunchaku, assistant_device=None):
    dialog = PreloadDialog(parent, root, compute, supports_nunchaku, assistant_device)
    if not dialog.winfo_viewable():
        dialog.wait_visibility()
    dialog.grab_set()
    dialog.focus_set()
    parent.wait_window(dialog)
    return dialog.result
