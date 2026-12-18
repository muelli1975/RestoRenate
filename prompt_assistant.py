"""Dark Tk editor for a single local image-editing prompt."""
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, ttk

import app_dialogs as dialogs
from assistant_backend import MODELS, assets, generate, local_gguf
from language import translate as tr
from methods import FIBO2_TURBO, TWO_IMAGE_METHODS
from portable_setup import NVIDIA, Setup, file_size
from theme import BORDER, GOLD_LIGHT, PANEL_BG, SECONDARY_BG, TEXT


class PromptAssistant(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.window, bg=PANEL_BG)
        self.withdraw()
        self.app = app
        self.title(tr('Prompt-Assistent'))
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
        self.rowconfigure(2, weight=1)
        self.rowconfigure(4, weight=1)
        top = tk.Frame(self, bg=PANEL_BG)
        top.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
        top.columnconfigure(0, weight=1)
        self.model = ttk.Combobox(top, state='readonly')
        self.model.grid(row=0, column=0, sticky='ew', padx=(0, 6))
        self.model.bind('<<ComboboxSelected>>', self.select_model)
        self.file_button = ttk.Button(top, text=tr('GGUF auswählen …'), command=self.browse)
        self.file_button.grid(row=0, column=1)
        self.update_models()
        self.draft = self.editor(1, tr('Bearbeitungsprompt'), 6)
        self.draft.insert('1.0', self.original)
        self.brief = self.editor(3, tr('Gewünschte Änderung'), 3)
        self.brief.bind('<Return>', self.enter)
        self.brief.bind('<Shift-Return>', lambda e: self.brief.event_generate('<<Newline>>') or 'break')
        self.brief.bind('<<Newline>>', lambda e: self.brief.insert('insert', '\n'))
        self.status = tk.StringVar()
        tk.Label(self, textvariable=self.status, bg=PANEL_BG, fg=TEXT, anchor='w', wraplength=430).grid(
            row=5, column=0, sticky='ew', padx=12)
        actions = tk.Frame(self, bg=PANEL_BG)
        actions.grid(row=6, column=0, sticky='e', padx=12, pady=(4, 12))
        self.send = ttk.Button(actions, text=tr('Entwurf erstellen'), command=self.submit)
        self.send.pack(side='left', padx=3)
        self.apply = ttk.Button(actions, text=tr('Prompt übernehmen'), command=self.accept)
        self.apply.pack(side='left', padx=3)
        ttk.Button(actions, text=tr('Schließen'), command=self.close).pack(side='left', padx=3)
        self.bind('<Escape>', lambda e: self.close())
        self.minsize(475, 355)
        self.geometry('600x450')
        self.deiconify()
        self.grab_set()
        self.brief.focus_set()

    def editor(self, row, label, height):
        tk.Label(self, text=label, bg=PANEL_BG, fg=GOLD_LIGHT).grid(
            row=row, column=0, sticky='w', padx=12, pady=(6, 2))
        area = tk.Frame(self, bg=PANEL_BG)
        area.grid(row=row+1, column=0, sticky='nsew', padx=12)
        field = tk.Text(area, height=height, width=30, wrap='word', bg=SECONDARY_BG, fg=TEXT,
                        insertbackground=TEXT, highlightbackground=BORDER, relief='flat', undo=True)
        scroll = ttk.Scrollbar(area, command=field.yview)
        scroll.pack(side='right', fill='y')
        field.configure(yscrollcommand=scroll.set)
        field.pack(side='left', fill='both', expand=True)
        return field

    def update_models(self):
        names = [tr('Qwen3.5-4B · Standard'), MODELS['gemma']]
        if self.custom:
            names.append(Path(self.custom).name)
        self.model.configure(values=names)
        self.model.current(('qwen', 'gemma', 'custom').index(self.key))

    def select_model(self, event=None):
        self.key = ('qwen', 'gemma', 'custom')[self.model.current()]
        self.app.config.update(assistant_model=self.key, assistant_gguf=self.custom)
        self.app.save_settings()

    def browse(self):
        name = filedialog.askopenfilename(parent=self, filetypes=[('GGUF', '*.gguf')])
        if name:
            try:
                self.custom = str(local_gguf(name))
            except (OSError, ValueError) as exc:
                dialogs.showerror(self.title(), str(exc), parent=self)
                return
            self.key = 'custom'
            self.update_models()
            self.select_model()

    def enter(self, event):
        if not self.busy:
            self.submit()
        return 'break'

    def submit(self):
        if self.busy:
            self.cancel.set()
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
        cuda = app.active_compute == NVIDIA
        model, runtime = assets(self.key, cuda)
        files = ([model] if model else []) + runtime
        remaining = 0
        for spec in files:
            path = setup.root / spec['path']
            if file_size(path) != spec['size']:
                partial = file_size(path.with_name(path.name + '.part')) or 0
                remaining += spec['size'] - partial if partial <= spec['size'] else spec['size']
        if remaining and not dialogs.askyesno(self.title(), tr('Für die Prompt-Assistenz {0:.0f} MB herunterladen?', remaining/1e6),
                                             parent=self, language=app.language, action=('Herunterladen', 'Download')):
            return
        self.busy = True
        self.status.set(tr('Sprachmodell wird vorbereitet …'))
        self.controls()
        def work():
            try:
                if cuda:
                    app.backend.close()
                result = generate(setup, self.key, self.custom, cuda, context, self.cancel)
                self.events.put(('result', (brief, result)))
            except Exception as exc:
                self.events.put(('error', str(exc)))
        Thread(target=work, daemon=True).start()
        self.after(80, self.poll)

    def controls(self):
        state = 'disabled' if self.busy else 'normal'
        for widget in (self.file_button, self.apply, self.draft, self.brief):
            widget.configure(state=state)
        self.model.configure(state='disabled' if self.busy else 'readonly')
        self.send.configure(text=tr('Abbrechen' if self.busy else 'Entwurf erstellen'))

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
                    self.brief.focus_set()
                return
        except Empty:
            self.after(80, self.poll)

    def accept(self):
        prompt = self.draft.get('1.0', 'end-1c').strip()
        if self.busy or not prompt:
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
