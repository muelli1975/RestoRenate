"""Stereo-Tools colors and TransCora widget states for the photo app."""
import tkinter as tk
from tkinter import ttk
import ui_standard

import customtkinter as ctk

APP_BG = '#111111'
SECONDARY_BG = '#181818'
PANEL_BG = '#202020'
HOVER_BG = '#282828'
BORDER = '#333333'
TEXT = '#f2f2f2'
MUTED = '#b8b8b8'
DISABLED = '#727272'
GOLD = '#9c7c38'
GOLD_LIGHT = '#c6a95e'
PREVIEW_BG = '#000000'


class _CheckBox(ctk.CTkCheckBox):
    """Keep the original box and caption as one keyboard target."""
    _over = _focused = _space_down = False
    _release = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        label = self._text_label
        label.configure(takefocus=self.register(lambda _: int(self.winfo_viewable() and self._state == 'normal')))
        label.bind('<FocusIn>', self._focus_in)
        label.bind('<FocusOut>', self._focus_out)
        label.bind('<KeyPress-space>', self._press_space)
        label.bind('<KeyRelease-space>', self._release_space)

    def _press_space(self, event):
        if self._release is not None:
            self.after_cancel(self._release)
            self._release = None
        if not self._space_down and self._state == 'normal':
            self._space_down = True
            self.toggle()
        return 'break'

    def _clear_space(self):
        self._space_down = False
        self._release = None

    def _release_space(self, event):
        if self._release is None:
            self._release = self.after_idle(self._clear_space)
        return 'break'

    def _focus_in(self, event):
        self._focused = True
        self._edge()
        # A tab into a scrolled catalogue must expose the entire checkbox.
        parent = self.master
        while parent is not None:
            if isinstance(parent, tk.Canvas) and parent.cget('scrollregion'):
                y = self.winfo_rooty() - parent.winfo_rooty()
                bottom = y + self.winfo_height() - parent.winfo_height()
                offset = min(y, 0) or max(bottom, 0)
                if offset:
                    upper, lower = parent.yview()
                    parent.yview_moveto(upper + offset*(lower-upper)/max(1,parent.winfo_height()))
            parent = parent.master

    def _focus_out(self, event):
        self._focused = self._space_down = False
        self._edge()

    def _on_enter(self, event=0):
        self._over = True
        self._edge()

    def _on_leave(self, event=0):
        self._over = False
        self._edge()

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        # CTk already draws the normal checked and unchecked borders.
        if self._over or self._focused:
            self._edge()

    def _edge(self):
        enabled = self._state == 'normal'
        color = self._fg_color if self._check_state else self._border_color
        if enabled and self._over and self._hover:
            color = self._hover_color
        color = self._apply_appearance_mode(color)
        canvas = self._canvas
        canvas.itemconfig('border_parts', fill=color, outline=color)
        canvas.delete('key_edge')
        if self._focused and enabled and not self._over:
            w = round(self._apply_widget_scaling(self._checkbox_width)) - 1
            h = round(self._apply_widget_scaling(self._checkbox_height)) - 1
            r = round(self._apply_widget_scaling(self._corner_radius))
            for line in ((r,0,w-r,0),(r,h,w-r,h),(0,r,0,h-r),(w,r,w,h-r)):
                canvas.create_line(*line, fill=GOLD_LIGHT, width=1, dash=(3,2), tags='key_edge')


def _checkbox_style(state):
    disabled = state == 'disabled'
    return dict(state=state, fg_color=DISABLED if disabled else GOLD,
                hover_color=DISABLED if disabled else GOLD_LIGHT)


def checkbox(parent, text, variable, command=None, *, state='normal', text_color_disabled=DISABLED):
    return _CheckBox(parent, text=text, variable=variable, command=command,
                           bg_color=PANEL_BG, **_checkbox_style(state),
                           border_color='#757575', checkmark_color=TEXT, text_color=TEXT,
                           text_color_disabled=text_color_disabled, checkbox_width=24, checkbox_height=24,
                           corner_radius=2, font=('Segoe UI', 13))


def set_control_state(widget, state):
    if isinstance(widget, ctk.CTkCheckBox):
        widget.configure(**_checkbox_style(state))
    else:
        widget.configure(state=state)


def attach_tooltip(widget, text):
    """Use the delayed tooltip treatment from StereoFine."""
    pending = None
    window = None

    def hide(_event=None):
        nonlocal pending, window
        if pending is not None:
            widget.after_cancel(pending)
            pending = None
        if window is not None:
            window.destroy()
            window = None

    def show():
        nonlocal pending, window
        pending = None
        window = tk.Toplevel(widget)
        window.withdraw()
        window.overrideredirect(True)
        tk.Label(window, text=text(), bg=PANEL_BG, fg=TEXT, padx=10, pady=8).pack()
        window.update_idletasks()
        x = min(widget.winfo_rootx(), widget.winfo_screenwidth() - window.winfo_reqwidth())
        y = widget.winfo_rooty() + widget.winfo_height() + 6
        window.geometry(f'+{max(0, x)}+{max(0, y)}')
        window.deiconify()

    def enter(_event=None):
        nonlocal pending
        hide()
        pending = widget.after(550, show)

    widget.bind('<Enter>', enter, add='+')
    for event in ('<Leave>', '<ButtonPress>', '<Unmap>', '<Destroy>'):
        widget.bind(event, hide, add='+')


def apply_theme(window):
    ctk.set_appearance_mode('dark')
    style = ttk.Style(window)
    style.theme_use('clam')
    style.configure('.', background=APP_BG, foreground=TEXT, font='TkDefaultFont',
                    bordercolor=BORDER, darkcolor=BORDER, lightcolor=BORDER)
    # Keep geometry and pre-map fallback ink. ui_standard paints mapped buttons.
    style.configure('TButton', background=SECONDARY_BG, foreground=TEXT, padding=(9, 5))
    style.map('TButton', foreground=[('disabled', DISABLED)])
    style.configure('Primary.TButton', foreground=GOLD_LIGHT)
    style.configure('TMenubutton', background=SECONDARY_BG, foreground=TEXT, padding=(9, 5), arrowcolor=GOLD_LIGHT)
    style.map('TMenubutton', background=[('active', HOVER_BG)], foreground=[('disabled', DISABLED)],
              arrowcolor=[('disabled', DISABLED)])
    for input_style in ('Input.TButton', 'Input.Primary.TButton', 'Input.TMenubutton'):
        style.configure(input_style, padding=(5, 2))
    style.configure('Prompt.Input.TMenubutton', width=0, padding=(2, 2))
    # Match Dreamhild's Prompt button without changing the other menu buttons.
    style.map('Prompt.Input.TMenubutton',
              bordercolor=[('focus', '!disabled', '!active', GOLD_LIGHT), ('active', GOLD)],
              arrowcolor=[('disabled', DISABLED)])
    style.configure('Method.Input.TMenubutton', background=PANEL_BG, anchor='w', padding=(5, 1, 5, 2))
    style.configure('TEntry', fieldbackground=SECONDARY_BG, foreground=TEXT, insertcolor=TEXT)
    style.map('TEntry', fieldbackground=[('disabled', SECONDARY_BG), ('readonly', SECONDARY_BG)],
              foreground=[('disabled', DISABLED), ('readonly', TEXT)])
    seed_border = [('disabled', BORDER), ('focus', GOLD_LIGHT), ('!focus', BORDER)]
    style.map('Seed.TEntry', bordercolor=seed_border, lightcolor=seed_border, darkcolor=seed_border)
    # Clam leaves the four corner pixels open and uses the widget background there.
    style.configure('Path.TEntry', background=PANEL_BG)
    style.map('Path.TEntry', background=[('readonly', PANEL_BG), ('disabled', PANEL_BG)])
    style.configure('TSpinbox', fieldbackground=SECONDARY_BG, background=HOVER_BG,
                    foreground=TEXT, insertcolor=TEXT, arrowcolor=GOLD_LIGHT)
    style.map('TSpinbox', fieldbackground=[('disabled', SECONDARY_BG)],
              foreground=[('disabled', DISABLED)], arrowcolor=[('disabled', DISABLED)])
    style.configure('TCombobox', fieldbackground=PANEL_BG, background=HOVER_BG, arrowcolor=GOLD_LIGHT)
    style.map('TCombobox', fieldbackground=[('disabled', PANEL_BG), ('readonly', PANEL_BG)],
              foreground=[('disabled', DISABLED), ('readonly', TEXT)], arrowcolor=[('disabled', DISABLED)],
              background=[('disabled', HOVER_BG), ('active', BORDER)],
              selectbackground=[('disabled', PANEL_BG), ('readonly', PANEL_BG)],
              selectforeground=[('disabled', DISABLED), ('readonly', TEXT)])
    # Target sizes need individually disabled menu entries. Keep the same
    # field, padding and arrow as Procedure, replacing only its editable area.
    def menu_layout(elements):
        for name, options in elements:
            if 'children' in options:
                options['children'] = list(menu_layout(options['children']))
            yield ('Menubutton.label' if name.endswith('textarea') else name), options
    style.layout('Target.TCombobox', list(menu_layout(style.layout('TCombobox'))))
    style.configure('Target.TCombobox', anchor='w', font='TkTextFont')
    ui_standard.control_colors(style, numbers=True)
    window.option_add('*TCombobox*Listbox.background', SECONDARY_BG)
    window.option_add('*TCombobox*Listbox.foreground', TEXT)
    window.option_add('*TCombobox*Listbox.selectBackground', HOVER_BG)
    window.option_add('*TCombobox*Listbox.selectForeground', TEXT)

    # Colour only the outer edge. Keep the existing padding, hover and disabled states.
    for role in ('TMenubutton', 'TEntry',
                 'TSpinbox', 'TCombobox'):
        edge = style.map(role, 'bordercolor')
        style.map(role, bordercolor=[('focus', '!disabled', '!active', GOLD_LIGHT), *edge])
        if role == 'TEntry':
            for option in ('lightcolor', 'darkcolor'):
                bevel = style.map(role, option)
                style.map(role, **{option: [('focus', '!disabled', style.lookup(role, option)), *bevel]})
        if role == 'TMenubutton':
            # Hide the dotted inner mark without changing the size of the widget.
            style.map(role, focuscolor=[('focus', '!disabled', '!active',
                                          style.lookup(role, 'background', ('focus',)))])

    def prepare_editor(event):
        field = event.widget
        if field.tk.getboolean(field.cget('undo')) and not field.bind('<Tab>'):
            field.bind('<Tab>', 'tk::TabToWindow [tk_focusNext %W]\nbreak')
            field.bind('<Shift-Tab>', 'tk::TabToWindow [tk_focusPrev %W]\nbreak')
            field.bind('<ISO_Left_Tab>', 'tk::TabToWindow [tk_focusPrev %W]\nbreak')

    window.bind_class('Text', '<Map>', prepare_editor, add='+')
    _bind_entry_focus(window)


def _bind_entry_focus(root):
    # CTk draws its own border around the native Entry. Restore the exact
    # per-field style on exit, including the original corner geometry.
    def enter(event):
        field = event.widget.master
        if not isinstance(field, (ctk.CTkEntry, ctk.CTkComboBox)):
            return
        if field.cget('state') == 'disabled' or hasattr(field, '_focus_edge'):
            return
        field._focus_edge = (field.cget('border_color'), field.cget('border_width'))
        field.configure(border_color='#c6a95e', border_width=1)

    def leave(event):
        field = event.widget.master
        if hasattr(field, '_focus_edge'):
            color, width = field._focus_edge
            del field._focus_edge
            field.configure(border_color=color, border_width=width)

    root.bind_class('Entry', '<FocusIn>', enter, add='+')
    root.bind_class('Entry', '<FocusOut>', leave, add='+')
