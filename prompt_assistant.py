"""Dark Tk editor for a single local image-editing prompt."""
from contextlib import nullcontext
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, ttk

import app_dialogs as dialogs
from assistant_backend import MODELS, assets, generate, local_gguf, selected_device
from language import translate as tr
from methods import FIBO2_TURBO, NO_PROMPT, TWO_IMAGE_METHODS
from portable_paths import ROOT
from portable_setup import Setup
from prompt_menu import TextEditMenu
from theme import BORDER, DISABLED, GOLD_LIGHT, HOVER_BG, PANEL_BG, SECONDARY_BG, TEXT


def text_scrollbar(field, *, command=None):
    """Keep the text width stable even when the vertical scrollbar is hidden."""
    parent = field.master
    bar = ttk.Scrollbar(parent, orient='vertical', command=command or field.yview)
    parent.columnconfigure(1, minsize=bar.winfo_reqwidth())
    def update(first, last):
        bar.set(first, last)
        if float(first) > 0 or float(last) < 1:
            if not bar.winfo_manager():
                bar.grid(row=0, column=1, sticky='ns')
        elif bar.winfo_manager():
            bar.grid_remove()
    field.configure(yscrollcommand=update)
    return bar


def field_focus(event):
    """Route a click without moving focus in response to generated text."""
    widget = event.widget
    window = widget.winfo_toplevel()
    if isinstance(widget, tk.Text):
        if str(widget.cget('state')) != 'disabled':
            widget.focus_set()
    elif isinstance(widget, (ttk.Button, ttk.Checkbutton, ttk.Menubutton, ttk.Combobox)):
        if widget.instate(('!disabled',)):
            widget.focus_set()
    elif isinstance(window.focus_get(), tk.Text) and isinstance(widget, (tk.Frame, ttk.Frame, tk.Label, ttk.Label)):
        window.focus_set()


class PromptAssistant(tk.Toplevel):
    def __init__(self, app, *, has_cuda):
        super().__init__(app.window, bg=PANEL_BG)
        self.withdraw()
        self.app = app
        self.title(tr('Prompt-Assistenz'))
        self.transient(app.window)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.events = Queue()
        self.cancel = Event()
        self.busy = False
        self.closing = False
        self.previous_request = ''
        self.original = app.prompt.get('1.0', 'end-1c')
        self.custom = app.config.get('assistant_gguf', '')
        key = app.config.get('assistant_model', 'qwen')
        self.key = key if key in MODELS or (key == 'custom' and self.custom) else 'qwen'
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.rowconfigure(3, weight=1)
        top = tk.Frame(self, bg=PANEL_BG)
        top.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
        top.columnconfigure(1, weight=1)
        tk.Label(top, text=tr('Sprachmodell'), bg=PANEL_BG, fg=TEXT).grid(row=0, column=0, padx=(0, 5))
        self.model_label = tk.StringVar(self, value=tr('Qwen3.5-4B · Standard'))
        self.model = ttk.Menubutton(top, style='Input.TMenubutton', textvariable=self.model_label)
        self.model.grid(row=0, column=1, sticky='ew')
        self.model_menu = tk.Menu(self.model, tearoff=False, postcommand=self.build_model_menu,
                                  background=SECONDARY_BG, foreground=TEXT,
                                  activebackground=HOVER_BG, activeforeground=TEXT)
        self.model.configure(menu=self.model_menu)
        self.model_choice = tk.StringVar(self)
        tk.Label(top, text=tr('Gerät'), bg=PANEL_BG, fg=TEXT).grid(row=0, column=2, padx=(12, 5))
        devices = ('NVIDIA (CUDA)', 'CPU') if has_cuda else ('CPU',)
        saved_device = app.config.get('assistant_device')
        self.device = ttk.Combobox(top, values=devices, width=14, state='readonly')
        self.device.set(selected_device(saved_device, has_cuda))
        self.device.grid(row=0, column=3, sticky='e')
        self.device.bind('<<ComboboxSelected>>', self.select_device)
        self.draft = self.editor(1, 6)
        self.draft.configure(font=('Segoe UI', 11), padx=12, pady=10, spacing2=2)
        self.draft.insert('1.0', self.original)
        self.message_label = tk.Label(self, text=tr('Nachricht'), bg=PANEL_BG, fg=TEXT,
                                      font=('Segoe UI', 10, 'bold'), anchor='w')
        self.message_label.grid(row=2, column=0, sticky='w', padx=12, pady=(6, 3))
        self.brief = self.editor(3, 3)
        self.bind('<Button-1>', field_focus, add='+')
        newline = self.brief.bind_class('Text', '<Return>')
        for key in ('Return', 'KP_Enter'):
            self.brief.bind(f'<{key}>', self.enter)
            self.brief.bind(f'<Shift-{key}>', newline + '\nbreak')
            self.brief.bind(f'<Control-{key}>', lambda _: 'break')
        self.status = tk.StringVar()
        tk.Label(self, textvariable=self.status, bg=PANEL_BG, fg=TEXT, anchor='w', wraplength=430).grid(
            row=4, column=0, sticky='ew', padx=12)
        actions = tk.Frame(self, bg=PANEL_BG)
        actions.grid(row=5, column=0, sticky='e', padx=12, pady=(4, 12))
        self.send = ttk.Button(actions, text=tr('Senden'), command=self.submit)
        self.send.pack(side='left', padx=3)
        self.apply = ttk.Button(actions, text=tr('Prompt übernehmen'), command=self.accept)
        self.apply.pack(side='left', padx=3)
        ttk.Button(actions, text=tr('Schließen'), command=self.close).pack(side='left', padx=3)
        self.bind('<Escape>', lambda e: self.close())
        # Measure the widest built-in name with the active language, font and display scale.
        self.update_idletasks()
        self.minsize(max(475, top.winfo_reqwidth() + 24), 355)
        self.model_label.set(self.model_names()[self.key])
        self.geometry('600x450')
        self.deiconify()
        self.brief.focus_set()

    def editor(self, row, height):
        area = tk.Frame(self, bg=PANEL_BG)
        area.grid(row=row, column=0, sticky='nsew', padx=12)
        field = tk.Text(area, height=height, width=30, wrap='word', bg=SECONDARY_BG, fg=TEXT,
                        insertbackground=TEXT, selectbackground=HOVER_BG, selectforeground=TEXT,
                        highlightthickness=1, highlightbackground=BORDER, highlightcolor=GOLD_LIGHT,
                        relief='flat', undo=True, padx=7, pady=6, font=('Segoe UI', 10))
        field.edit_menu = TextEditMenu(field, dict(tearoff=False, background=SECONDARY_BG, foreground=TEXT,
                                                  activebackground=HOVER_BG, activeforeground=TEXT,
                                                  disabledforeground=DISABLED), self.app.language)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        field.grid(row=0, column=0, sticky='nsew')
        field.scrollbar = text_scrollbar(field)
        return field

    def model_names(self):
        names = {'qwen': tr('Qwen3.5-4B · Standard'), 'gemma': MODELS['gemma']}
        if self.custom:
            names['custom'] = Path(self.custom).name
        return names

    def build_model_menu(self):
        menu = self.model_menu
        menu.delete(0, 'end')
        self.model_choice.set(self.key)
        names = self.model_names()
        for key, name in names.items():
            menu.add_radiobutton(selectcolor=GOLD_LIGHT, label=name, value=key, variable=self.model_choice,
                                 command=lambda key=key: self.select_model(key))
        menu.add_separator()
        if self.custom:
            menu.add_command(label=tr('Eigene GGUF aus der Liste entfernen'), command=self.forget_custom)
        menu.add_command(label=tr('GGUF-Datei öffnen …'), command=self.browse)

    def select_model(self, key, path=None):
        if key == 'custom':
            try:
                self.custom = str(local_gguf(path or self.custom))
            except (OSError, ValueError) as exc:
                self.model_choice.set(self.key)
                dialogs.showerror(self.title(), str(exc), parent=self)
                return
        self.key = key
        self.model_label.set(self.model_names()[self.key])
        self.app.config.update(assistant_model=self.key, assistant_gguf=self.custom)
        self.app.save_settings()

    def forget_custom(self):
        self.custom = ''
        self.select_model('qwen' if self.key == 'custom' else self.key)

    def browse(self):
        current = Path(self.custom).parent if self.custom else None
        name = filedialog.askopenfilename(parent=self, title=tr('GGUF-Datei öffnen …'),
                                          initialdir=current if current and current.is_dir() else ROOT,
                                          filetypes=[('GGUF', '*.gguf'), (tr('Alle Dateien'), '*')])
        if name:
            self.select_model('custom', name)

    def select_device(self, _event):
        self.app.config['assistant_device'] = self.device.get()
        self.app.save_settings()

    def enter(self, event):
        if not self.busy:
            self.submit()
        return 'break'

    def submit(self):
        if self.busy:
            self.cancel.set()
            return
        if self.app.closing or self.app.current_method in NO_PROMPT:
            return
        brief = self.brief.get('1.0', 'end-1c').strip()
        if not brief:
            self.brief.focus_set()
            return
        app = self.app
        context = dict(method=app.method.get(), image_1_available=bool(app.sources),
                       image_2_available=bool(app.second_image and app.current_method in TWO_IMAGE_METHODS),
                       current_prompt=self.draft.get('1.0', 'end-1c'), request=brief)
        if app.current_method == FIBO2_TURBO and context['image_2_available']:
            context['image_references'] = 'Use the exact placeholders <image_1> and <image_2> in the prompt.'
        if self.previous_request:
            context['previous_request'] = self.previous_request
        self.cancel.clear()
        def transfer(name, current, total, phase):
            self.events.put(('status', f'{phase} · {name} · {current/1e6:.0f}/{total/1e6:.0f} MB'))
        setup = Setup(notify=lambda msg:self.events.put(('status',msg)),
                      transfer=transfer, cancelled=self.cancel.is_set)
        cuda = self.device.get() == 'NVIDIA (CUDA)'
        model, runtime = assets(self.key, cuda)
        files = ([model] if model else []) + runtime
        remaining = sum(setup.remaining_downloads(files).values())
        if remaining and not dialogs.askyesno(self.title(), tr('Für die Prompt-Assistenz {0:.0f} MB herunterladen?', remaining/1e6),
                                             parent=self, language=app.language, action=('Herunterladen', 'Download')):
            return
        self.busy = True
        self.status.set(tr('Sprachmodell wird vorbereitet …'))
        self.controls()
        def work():
            try:
                gpu = app.gpu_turn(self.cancel, setup.notify, assistant=True) if cuda else nullcontext()
                result = generate(setup, self.key, self.custom, cuda, context, self.cancel, gpu=gpu)
                self.events.put(('result', (brief, result)))
            except Exception as exc:
                self.events.put(('error', str(exc)))
        Thread(target=work, daemon=True).start()
        self.after(80, self.poll)

    def controls(self):
        state = 'disabled' if self.busy else 'normal'
        for widget in (self.model, self.draft, self.brief):
            widget.configure(state=state)
        for field in (self.draft, self.brief):
            field.configure(highlightcolor=BORDER if self.busy else GOLD_LIGHT)
        self.device.configure(state='disabled' if self.busy else 'readonly')
        has_prompt = self.app.current_method not in NO_PROMPT
        self.apply.configure(state='normal' if has_prompt and not self.busy else 'disabled')
        self.send.configure(text=tr('Abbrechen' if self.busy else 'Senden'),
                            state='normal' if self.busy or has_prompt else 'disabled')

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == 'status':
                    self.status.set(value)
                    continue
                self.busy = False
                self.controls()
                self.status.set('')
                if self.closing:
                    self.destroy()
                    return
                if self.cancel.is_set():
                    self.status.set(tr('Abgebrochen'))
                elif kind == 'error':
                    dialogs.showerror(self.title(), value, parent=self)
                else:
                    self.previous_request, prompt = value
                    self.draft.delete('1.0', 'end')
                    self.draft.insert('1.0', prompt)
                    self.brief.delete('1.0', 'end')
                return
        except Empty:
            self.after(80, self.poll)

    def accept(self):
        prompt = self.draft.get('1.0', 'end-1c').strip()
        if self.busy or not prompt or self.app.current_method in NO_PROMPT or self.app.closing:
            return
        field = self.app.prompt
        field.edit_separator()
        field.replace('1.0', 'end-1c', prompt)
        field.edit_separator()
        self.app.prompt_changed(None)
        self.app.save_settings()
        self.destroy()

    def close(self):
        if self.busy:
            self.closing = True
            self.cancel.set()
            self.send.configure(state='disabled')
            self.status.set(tr('Abbruch läuft …'))
        else:
            self.destroy()
