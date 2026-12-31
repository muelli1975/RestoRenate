"""Transient LUT preview and output controls for the comparison pane."""
import ui_standard as ui
from dialog_buttons import DialogButton
from titlebar import bind_dialog_caption
from portable_paths import ROOT
from model_hints import pointer_work_area
import tkinter as tk
from tkinter import font, ttk

import customtkinter as ctk

from language import translate
from looks import Look, catalog
from selection_menu import SelectionMenu
from slider_gestures import bind_slider_wheel, bind_slider_reset
from theme import BORDER, DISABLED, GOLD, GOLD_LIGHT, PANEL_BG, SECONDARY_BG, TEXT, attach_tooltip, checkbox, set_control_state

SECTIONS = {
    'film': 'Farbfilm & Kameralooks', 'monochrome': 'Schwarzweiß & Tonung',
    'cinema': 'Kino-Looks', 'night': 'Nacht & Effekte',
    'retro': 'Retro & Labor', 'mood': 'Licht & Stimmung',
}


class LookControls:
    def __init__(self, app, parent, menu_colors):
        self.app = app
        self.view = app.compare
        self.enabled = tk.BooleanVar(master=parent, value=False)
        self.keep = tk.BooleanVar(master=parent, value=False)
        self.kept_look = None
        pref = app.config.get('lut')
        pref = pref if isinstance(pref, dict) else {}
        self.first_key = next(iter(catalog()))
        self.key = tk.StringVar(master=parent, value=self.first_key)
        amount = pref.get('strength')
        self.strength = tk.DoubleVar(master=parent, value=amount if type(amount) is int and 0 <= amount <= 100 else 100)
        self.hover = None
        self.hover_menu = None
        self.held = set()
        self.release_jobs = {}
        self.used_c = False
        self.result = False
        self.available = False
        frame = self.frame = tk.Frame(parent, bg=PANEL_BG)
        frame.columnconfigure(0, weight=1)
        row = self.settings = tk.Frame(frame, bg=PANEL_BG)
        row.grid(row=0, column=0, sticky='ew')
        row.columnconfigure(2, weight=1)
        row.columnconfigure(3, weight=1)
        self.check = app.labelled(checkbox, row, 'LUT anwenden', variable=self.enabled, command=self.toggle_changed)
        self.check.grid(row=0, column=0, sticky='w', padx=(0, ui.GAP_CONTROL))
        self.keep_check = app.labelled(checkbox, row, 'Beibehalten', variable=self.keep, command=self.toggle_keep)
        self.keep_check.grid(row=0, column=1, sticky='w', padx=(0, ui.GAP_CONTROL))
        attach_tooltip(self.keep_check, lambda: translate('LUT und Stärke für weitere Bilder übernehmen.'))
        self.menu_colors = menu_colors
        # Keep the field's minimum size independent of the selected preset.
        self.picker = tk.Frame(row, bg=PANEL_BG)
        self.picker.grid(row=0, column=2, sticky='ew', padx=(0, ui.GAP_CONTROL))
        self.picker.pack_propagate(False)
        self.choose = ttk.Menubutton(self.picker, style='Input.TMenubutton')
        self.choose.pack(fill='both', expand=True)
        self.menu = None
        # Use StereoFine's LUT slider widget, range and colour treatment.
        self.slider = ctk.CTkSlider(row, from_=0, to=100, width=68, number_of_steps=100,
                                    variable=self.strength, command=self.set_strength, bg_color=PANEL_BG,
                                    fg_color=BORDER, progress_color=GOLD,
                                    button_color=GOLD_LIGHT, button_hover_color=GOLD_LIGHT)
        self.slider.grid(row=0, column=3, sticky='ew')
        self.value = ctk.CTkLabel(row, width=36, height=20, fg_color=PANEL_BG, anchor='e',
                                  text_color=TEXT, font=('Segoe UI', 13))
        self.value.grid(row=0, column=4, padx=(2, ui.GAP_CONTROL))
        self.save_button = app.labelled(ttk.Button, frame, 'Variante mit LUT speichern',
                                       command=app.create_lut_variant, style='Input.TButton')
        self.save_button.grid(row=0, column=1, sticky='e')
        frame.bind('<Configure>', self.fit_actions)
        bind_slider_wheel(self.slider, self.can_edit_strength, lambda ticks: self.step(5 * ticks))
        bind_slider_reset(self.slider, self.can_edit_strength, lambda: self.set_strength(100))
        app.window.bind('<KeyPress>', self.key_press, add='+')
        app.window.bind('<KeyRelease>', self.key_release, add='+')
        app.window.bind('<FocusOut>', self.check_focus, add='+')
        self.localize()

    def localize(self):
        previous = self.menu
        self.menu = SelectionMenu(self.choose, self.key, **self.menu_colors, postcommand=self.begin_menu)
        self.menu.bind('<Unmap>', self.end_menu)
        groups = {}
        section = 'film'
        for key, entry in catalog().items():
            section = entry.get('section', section)
            groups.setdefault(section, []).append((key, entry))
        for section, options in groups.items():
            group = tk.Menu(self.menu, **self.menu_colors)
            for key, entry in options:
                self.menu.add_choice(self.label(entry), key, lambda k=key: self.select(k), menu=group)
            group.bind('<<MenuSelect>>', lambda event, g=group, opts=options: self.highlight(g, opts))
            group.bind('<Unmap>', lambda event, g=group: self.end_menu(event, g))
            self.menu.add_category(translate(SECTIONS[section]), group)
        self.menu.update_marks()
        self.choose.configure(menu=self.menu)
        if previous is not None:
            previous.destroy()
        picker_font = font.Font(self.choose, font=ttk.Style(self.choose).lookup(self.choose.cget('style'), 'font'))
        longest = max((self.label(entry) for entry in catalog().values()), key=picker_font.measure)
        self.choose.configure(text=longest)
        self.picker.configure(width=self.choose.winfo_reqwidth(), height=self.choose.winfo_reqheight())
        self.refresh()
        self.frame.after_idle(self.fit_actions)

    def fit_actions(self, _event=None):
        needed = self.settings.winfo_reqwidth() + self.save_button.winfo_reqwidth()
        compact = self.frame.winfo_width() < needed
        if self.save_button.grid_info()['row'] != int(compact):
            self.save_button.grid_configure(row=int(compact), column=0 if compact else 1,
                                            columnspan=2 if compact else 1, pady=(ui.GAP_LABEL if compact else 0, 0))

    def label(self, entry):
        return entry.get('name_en', entry['name']) if self.app.language == 'en' else entry['name']

    def look(self):
        return Look(self.key.get(), round(self.strength.get()))

    def armed(self):
        return self.look() if self.enabled.get() and round(self.strength.get()) else None

    def update_image(self, has_input, has_result, *, showing_result, busy):
        self.result = has_result
        self.available = has_input and not busy and (has_result or not showing_result)
        self.refresh()

    def clear(self, *, reset_armed=True):
        self.hover = self.hover_menu = None
        self.cancel_keys()
        if reset_armed:
            self.enabled.set(False)

    def load_input(self, *, use_kept):
        self.key.set(self.first_key)
        self.set_look(self.kept_look if use_kept else None)

    def set_look(self, look):
        self.clear()
        if look is not None:
            self.key.set(look.key)
            self.strength.set(look.strength)
            self.enabled.set(True)

    def toggle_keep(self):
        self.kept_look = self.look() if self.keep.get() else None

    def update_kept_look(self):
        if self.keep.get() and not self.result:
            self.kept_look = self.look()

    def toggle_changed(self):
        self.hover = self.hover_menu = None
        self.refresh()

    def begin_menu(self):
        self.hover = self.hover_menu = None

    def highlight(self, group, options):
        active = group.index('active')
        self.hover_menu = group
        self.hover = options[active][0] if active is not None else None
        self.refresh()

    def end_menu(self, _event, group=None):
        if group is None or self.hover_menu is group:
            self.hover = self.hover_menu = None
            self.refresh()

    def select(self, key):
        if key != self.key.get():
            self.key.set(key)
        self.hover = self.hover_menu = None
        self.update_kept_look()
        self.refresh()

    def set_strength(self, value):
        if self.can_edit_strength():
            self.strength.set(round(float(value)))
            self.update_kept_look()
            self.refresh()

    def step(self, amount):
        self.set_strength(max(0, min(100, round(self.strength.get()) + amount)))

    def can_edit_strength(self):
        return self.available and self.enabled.get()

    @staticmethod
    def is_text_input(widget):
        return isinstance(widget, (tk.Text, tk.Entry, ttk.Entry, ttk.Combobox, ttk.Spinbox, tk.Spinbox))

    def check_focus(self, _event=None):
        if self.held:
            self.view.after_idle(self.cancel_keys_if_unfocused)

    def cancel_keys_if_unfocused(self):
        focus = self.app.window.focus_get()
        if focus is None or focus.winfo_toplevel() is not self.app.window or self.is_text_input(focus):
            self.cancel_keys()

    def key_press(self, event):
        widget = event.widget
        if self.is_text_input(widget) or isinstance(widget, tk.Menu):
            return None
        key = event.keysym.lower()
        if pending := self.release_jobs.pop(key, None):
            self.view.after_cancel(pending)
        if event.state & 0x0c:  # Ctrl / Alt combinations belong to the application.
            return None
        if key == 'z' and self.view.before_image is not None:
            if key not in self.held:
                self.held.add(key)
                self.view.hold_detail()
            return 'break'
        if self.available and key == 'c':
            if key not in self.held:
                self.held.add(key)
                self.used_c = False
            return 'break'
        if self.available and 'c' in self.held and key in ('left', 'right', 'up', 'down'):
            self.used_c = True
            if not self.enabled.get():
                self.enabled.set(True)
            if key in ('left', 'right'):
                order = list(catalog())
                index = order.index(self.key.get()) + (1 if key == 'right' else -1)
                self.select(order[index % len(order)])
            else:
                self.step(5 if key == 'up' else -5)
            return 'break'
        if widget is self.view and key in ('left', 'right'):
            return self.view.nudge(-0.025 if key == 'left' else 0.025)
        return None

    def key_release(self, event):
        key = event.keysym.lower()
        if key not in self.held:
            return None
        if key not in self.release_jobs:
            # X11 can emit adjacent synthetic release/press events for a held key.
            self.release_jobs[key] = self.view.after(15, self.finish_release, key)
        return 'break'

    def finish_release(self, key):
        self.release_jobs.pop(key, None)
        self.held.discard(key)
        if key == 'z':
            self.view.release_detail()
        elif not self.used_c and self.available:
            self.enabled.set(not self.enabled.get())
            self.toggle_changed()

    def cancel_keys(self, _event=None):
        for job in self.release_jobs.values():
            self.view.after_cancel(job)
        self.release_jobs.clear()
        self.held.clear()
        self.view.release_detail()

    def refresh(self):
        active = self.available and self.enabled.get()
        state = 'normal' if active else 'disabled'
        set_control_state(self.check, 'normal' if self.available else 'disabled')
        set_control_state(self.keep_check, 'normal' if self.available else 'disabled')
        self.choose.configure(state=state, text=self.label(catalog()[self.key.get()]))
        self.slider.configure(state=state, progress_color=GOLD if active else BORDER,
                              button_color=GOLD_LIGHT if active else DISABLED,
                              button_hover_color=GOLD_LIGHT if active else DISABLED)
        self.value.configure(text=f'{round(self.strength.get())} %', text_color=TEXT if active else DISABLED)
        self.save_button.configure(state='normal' if active and round(self.strength.get()) else 'disabled')
        look = Look(self.hover or self.key.get(), round(self.strength.get())) if active else None
        basis = self.view.after_image if self.result else self.view.before_image
        self.view.preview_look(basis if look is not None else None, look)
        comparable = self.available and (self.result or look is not None)
        self.app.compare_save.configure(state='normal' if comparable else 'disabled')
        self.app.after_heading.configure(text=translate('LUT-Vorschau' if active else 'Nachher'),
                                         fg=GOLD_LIGHT if active else TEXT)


def open_controls(app):
    current = getattr(app, 'controls_help', None)
    if current is not None and current.winfo_exists():
        current.destroy()
        return 'break'
    app.controls_help = controls_dialog(app.window)
    return 'break'


# Sections stay together when the two panels stack on a narrow screen.
GUIDE_COLUMNS = (
    (
        ('Ansicht und Ergebnisse', (
            ('Trennlinie mit der linken Maustaste ziehen', 'Vorher und Nachher vergleichen'),
            ('Doppelklick auf den Griff', 'Trennlinie zentrieren'),
            ('← / →', 'Nach einem Klick ins Vorschaubild die Trennlinie verschieben'),
            ('Kopie exportieren …', 'Gespeichertes Ergebnis in voller Auflösung in einem anderen Format sichern'),
            ('Vergleich speichern', 'Mit der aktuellen Teilung speichern'),
            ('Nur skalieren', 'Kleinere Ziele mit Lanczos, größere mit dem gewählten Upscaler skalieren. Bei Ordnern gilt das für jedes Bild einzeln.'),
            ('Mausrad', 'Ansichtszoom'),
            ('Mitteltaste + Ziehen', 'Vergrößerte Ansicht verschieben'),
            ('Strg + 1', '100-%-Ansicht'),
            ('Z halten', 'Temporäre 100-%-Ansicht'),
            ('Strg + 0 / Esc / Doppelklick ins Bild', 'Ansicht einpassen'),
            ('Bild auf / Bild ab', 'Vorheriges / nächstes Ergebnis'),
            ('F1', 'Bedienhilfe öffnen oder schließen'),
            ('Enter / Umschalt + Enter', 'Im Prompt-Assistenten: Senden / neue Zeile'),
        )),
        ('LUT', (
            ('C', 'LUT ein-/ausschalten'),
            ('C halten + ← / →', 'Durch Looks blättern'),
            ('C halten + ↑ / ↓', 'LUT-Stärke um 5 Prozentpunkte ändern'),
            ('Beibehalten', 'LUT und Stärke für das nächste Eingabebild übernehmen'),
        )),
    ),
    (
        ('Bildbearbeitungsregler', (
            ('Umschalt + Mausrad', 'Bildbearbeitungsregler über Schiene oder Griff verstellen'),
            ('Doppelklick', 'Bildbearbeitungsregler auf Standardwert zurücksetzen'),
        )),
        ('Ausschnitt', (
            ('Original (Standard)', 'Seitenverhältnis des Eingabebildes beibehalten'),
            ('Mit der linken Maustaste im Rahmen ziehen', 'Ausschnitt verschieben'),
            ('An einem Griff ziehen', 'Größe des Ausschnitts ändern'),
            ('Pfeiltasten', 'Ausschnitt um 1 px verschieben'),
            ('Strg + Pfeiltasten', 'Ausschnitt um 5 px verschieben'),
            ('Ränder einpassen', 'Leere Bildränder aus dem Ausschnitt nehmen'),
            ('Enter / Esc', 'Im Bild: übernehmen / verwerfen'),
        )),
        ('Horizont und Perspektive', (
            ('Umschalt + ← / →', 'Horizont um 0,1° nach links / rechts drehen'),
            ('Umschalt + ↑ / ↓', 'Obere / untere Bildkante verbreitern'),
            ('Zahlenfeld + Enter', 'Eingegebenen Wert anwenden'),
            ('Raster', '3 × 3 beim Beschneiden, 9 × 9 beim Ausrichten'),
        )),
    ),
)


class GuidePanels(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=PANEL_BG)
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, bg=PANEL_BG, highlightthickness=0, width=1, height=1)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        self.scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.body = tk.Frame(self.canvas, bg=PANEL_BG)
        self.window_item = self.canvas.create_window(0, 0, anchor='nw', window=self.body)
        self.bold = font.nametofont('TkDefaultFont').copy()
        self.bold.configure(weight='bold')
        self.scale = self.winfo_fpixels('1i') / 96
        self.panels = []
        self.labels = []
        self.rows = []
        self.columns = 0
        self.pending_scroll = None
        self.canvas.bind('<Configure>', lambda event: self.arrange(event.width, self.winfo_width()))
        self.body.bind('<Configure>', self.schedule_scroll)
        parent.bind('<MouseWheel>', self.scroll)
        parent.bind('<Button-4>', lambda event: self.scroll(event, -1))
        parent.bind('<Button-5>', lambda event: self.scroll(event, 1))

    def px(self, logical):
        return round(logical * self.scale)

    def build_columns(self, columns):
        for panel in self.panels:
            panel.destroy()
        self.panels.clear()
        self.labels.clear()
        self.rows.clear()
        self.columns = columns
        # The existing two-column order keeps related topics together. At other
        # widths, move complete topics and balance the number of shortcuts.
        if columns == 2:
            groups = GUIDE_COLUMNS
        else:
            groups = [[] for _ in range(columns)]
            heights = [0] * columns
            for block in GUIDE_COLUMNS:
                for heading, entries in block:
                    index = min(range(columns), key=heights.__getitem__)
                    groups[index].append((heading, entries))
                    heights[index] += len(entries) + 2
        self.row_height = self.px(30)
        self.text_font = font.nametofont('TkDefaultFont')
        ascent = max(f.metrics('ascent') for f in (self.bold, self.text_font))
        descent = max(f.metrics('descent') for f in (self.bold, self.text_font))
        base = max(self.px(ui.GAP_LABEL), (self.row_height - ascent - descent) // 2)

        def padding(face):
            return (base + ascent - face.metrics('ascent'), base + descent - face.metrics('descent'))

        for index, sections in enumerate(groups):
            panel = tk.Frame(self.body, bg=SECONDARY_BG, padx=self.px(ui.INSET), pady=self.px(ui.HALF_CONTROL))
            panel.columnconfigure(1, weight=1)
            panel.grid(row=0, column=index, sticky='nsew',
                       padx=(self.px(ui.HALF_CONTROL) if index else 0, self.px(ui.HALF_CONTROL) if index + 1 < columns else 0))
            self.panels.append(panel)
            row = 0
            for heading, entries in sections:
                if row:
                    tk.Frame(panel, bg=BORDER, height=1).grid(row=row, column=0, columnspan=2,
                                                               sticky='ew', pady=(self.px(ui.GAP_CONTROL), self.px(ui.GAP_CONTROL) - 1))
                    row += 1
                panel.rowconfigure(row, minsize=self.px(28) + self.px(ui.GAP_LABEL))
                title = tk.Label(panel, bg=SECONDARY_BG, fg=TEXT, font=self.bold, padx=0, pady=0, anchor='w', justify='left')
                title.grid(row=row, column=0, columnspan=2, sticky='w', pady=(0, self.px(ui.GAP_LABEL)))
                self.labels.append((title, heading))
                row += 1
                for key, action in entries:
                    panel.rowconfigure(row, minsize=self.row_height)
                    shortcut = tk.Label(panel, bg=SECONDARY_BG, fg=GOLD_LIGHT, font=self.bold, justify='right',
                                        padx=0, pady=0, borderwidth=0, highlightthickness=0)
                    shortcut.grid(row=row, column=0, sticky='ne', padx=(0, self.px(ui.GAP_CONTROL)), pady=padding(self.bold))
                    description = tk.Label(panel, bg=SECONDARY_BG, fg=TEXT, justify='left',
                                           padx=0, pady=0, borderwidth=0, highlightthickness=0)
                    description.grid(row=row, column=1, sticky='nw', padx=(self.px(ui.GAP_CONTROL), 0), pady=padding(self.text_font))
                    self.labels.extend(((shortcut, key), (description, action)))
                    self.rows.append((shortcut, description))
                    row += 1
                if heading == 'Ausschnitt':
                    note = tk.Label(panel, bg=SECONDARY_BG, fg=TEXT, justify='left',
                                    padx=0, pady=0, borderwidth=0, highlightthickness=0)
                    note.grid(row=row, column=0, columnspan=2, sticky='w', pady=(ui.GAP_LABEL, 0))
                    self.labels.append((note, 'Pfeiltasten wirken, wenn das Beschnittbild den Fokus hat.'))
                    self.focus_note = note
                    row += 1
        for label, source in self.labels:
            label.configure(text=translate(source))
        for index in range(3):
            self.body.columnconfigure(index, weight=int(index < columns),
                                      uniform='guide' if index < columns else '')

    def arrange(self, canvas_width, viewport_width):
        logical = (viewport_width + 2 * self.px(16)) / self.scale
        columns = 3 if logical >= 1250 else 2 if logical >= 820 else 1
        if columns != self.columns:
            self.build_columns(columns)
        width = max(60, (canvas_width - 2 * self.px(ui.HALF_CONTROL) * (columns - 1)) // columns
                    - 2 * self.px(ui.INSET))
        available = width - 2 * self.px(ui.GAP_CONTROL) - 2
        for panel in self.panels:
            rows = [(key, action) for key, action in self.rows if key.master is panel]
            natural = max((self.bold.measure(key.cget('text')) for key, _ in rows), default=0)
            keys = min(natural, int(available * .44))
            for key, action in rows:
                key.configure(wraplength=max(24, keys))
                action.configure(wraplength=max(30, available - keys))
        for label, _ in self.labels:
            if int(label.grid_info()['columnspan']) == 2:
                label.configure(wraplength=max(30, width - 4))
        self.canvas.itemconfigure(self.window_item, width=canvas_width)
        self.schedule_scroll()

    def schedule_scroll(self, _event=None):
        if self.pending_scroll is None:
            self.pending_scroll = self.after_idle(self.update_scroll)

    def update_scroll(self):
        self.pending_scroll = None
        self.canvas.configure(scrollregion=self.canvas.bbox(self.window_item))
        needed = self.body.winfo_reqheight() > self.canvas.winfo_height()
        if needed and not self.scrollbar.winfo_manager():
            self.scrollbar.grid(row=0, column=1, sticky='ns')
        elif not needed and self.scrollbar.winfo_manager():
            self.scrollbar.grid_remove()
            self.canvas.yview_moveto(0)

    def scroll(self, event, steps=None):
        if not self.scrollbar.winfo_ismapped():
            return
        if steps is None:
            steps = (event.delta < 0) - (event.delta > 0)
        self.canvas.yview_scroll(steps, 'units')
        return 'break'


def controls_dialog(parent):
    dialog = tk.Toplevel(parent)
    dialog.withdraw()
    bind_dialog_caption(dialog)
    dialog.attributes('-alpha', 0)
    dialog.transient(parent)
    if dialog.tk.call('tk', 'windowingsystem') == 'win32':
        dialog.iconbitmap(str(ROOT / 'assets/restorenate.ico'))
    dialog.configure(bg=PANEL_BG)
    heading_font = font.nametofont('TkDefaultFont').copy()
    heading_font.configure(size=17, weight='bold')
    dialog.heading_font = heading_font
    heading = tk.Label(dialog, fg=GOLD_LIGHT, bg=PANEL_BG, font=heading_font)
    panels = GuidePanels(dialog)
    px = panels.px
    heading.pack(anchor='w', padx=px(ui.INSET), pady=(px(ui.INSET), px(ui.GAP_CONTROL)))
    close_button = DialogButton(dialog, command=dialog.destroy)
    close_button.pack(side='bottom', pady=(px(ui.GAP_LABEL), px(ui.GAP_CONTROL)))
    panels.pack(fill='both', expand=True, padx=panels.px(ui.INSET))

    def localize(_event=None):
        title = translate('Bedienhilfe')
        dialog.title(title)
        heading.configure(text=title)
        for label, text in panels.labels:
            label.configure(text=translate(text))
        close_button.configure(text=translate('Schließen'))
        if panels.columns:
            panels.arrange(panels.canvas.winfo_width(), panels.winfo_width())

    dialog.bind('<<LanguageChanged>>', localize)
    dialog.bind('<Escape>', lambda _event: dialog.destroy())
    dialog.bind('<F1>', lambda _event: dialog.destroy())
    localize()
    cx = parent.winfo_rootx() + parent.winfo_width() // 2
    cy = parent.winfo_rooty() + parent.winfo_height() // 2
    left, top, right, bottom = pointer_work_area(parent, cx, cy)
    available = right - left - panels.px(48)
    width = min(available, panels.px(1040 if available >= panels.px(820) else 620))
    height_limit = max(220, bottom - top - panels.px(52))
    dialog.minsize(min(400, width), min(220, height_limit))

    # Measure after mapping: native fonts, wrapping and the actual button bar
    # are now laid out. The transparent window stays invisible until it fits.
    dialog.geometry(f'{width}x{height_limit}')
    dialog.deiconify()
    dialog.update_idletasks()
    chrome = dialog.winfo_height() - panels.canvas.winfo_height()
    height = panels.body.winfo_reqheight() + chrome
    if height > height_limit and available >= panels.px(1250):
        # Use the third column on opening only when it reduces vertical overflow.
        wider = min(available, panels.px(1360))
        dialog.geometry(f'{wider}x{height_limit}')
        dialog.update_idletasks()
        wide_height = panels.body.winfo_reqheight() + chrome
        if wide_height < height:
            width, height = wider, wide_height
    height = min(height, height_limit)
    # Tk places the outer frame but measures the client area. Reserve room
    # for the native window frame as well as respecting the monitor work area.
    x = max(left, min(right - width - panels.px(16), cx - width // 2))
    y = max(top, min(bottom - height - panels.px(48), cy - height // 2))
    dialog.geometry(f'{width}x{height}+{x}+{y}')
    dialog.update_idletasks()
    dialog.attributes('-alpha', 1)
    dialog.focus_set()
    return dialog
