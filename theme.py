"""Stereo-Tools colors and TransCora widget states for the photo app."""
import tkinter as tk
from tkinter import ttk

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


def checkbox(parent, text, variable, command=None):
    return ctk.CTkCheckBox(parent, text=text, variable=variable, command=command,
                           bg_color=PANEL_BG, fg_color=GOLD, hover_color=GOLD_LIGHT,
                           border_color=BORDER, checkmark_color=TEXT, text_color=TEXT,
                           text_color_disabled=DISABLED, corner_radius=4, font=('Segoe UI', 13))


def set_control_state(widget, state):
    if isinstance(widget, ctk.CTkCheckBox):
        widget.configure(state=state, fg_color=DISABLED if state == 'disabled' else GOLD,
                         hover_color=DISABLED if state == 'disabled' else GOLD_LIGHT)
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
    style.configure('.', background=APP_BG, foreground=TEXT, font=('Segoe UI', 10),
                    bordercolor=BORDER, darkcolor=BORDER, lightcolor=BORDER)
    style.configure('TButton', background=SECONDARY_BG, foreground=TEXT, padding=(9, 5), focusthickness=1,
                    focuscolor=GOLD_LIGHT)
    style.map('TButton', background=[('disabled', SECONDARY_BG), ('active', HOVER_BG)],
              foreground=[('disabled', DISABLED)], bordercolor=[('disabled', BORDER), ('active', GOLD)],
              darkcolor=[('disabled', BORDER), ('active', GOLD)], lightcolor=[('disabled', BORDER), ('active', GOLD)])
    style.configure('Primary.TButton', background=SECONDARY_BG, foreground=GOLD_LIGHT,
                    bordercolor=GOLD, darkcolor=GOLD, lightcolor=GOLD)
    style.map('Primary.TButton', background=[('disabled', SECONDARY_BG), ('active', GOLD_LIGHT)],
              foreground=[('disabled', DISABLED), ('active', APP_BG)],
              bordercolor=[('disabled', BORDER), ('active', GOLD_LIGHT)],
              darkcolor=[('disabled', BORDER), ('active', GOLD_LIGHT)],
              lightcolor=[('disabled', BORDER), ('active', GOLD_LIGHT)])
    style.configure('TMenubutton', background=SECONDARY_BG, foreground=TEXT, padding=(9, 5), arrowcolor=GOLD_LIGHT)
    style.map('TMenubutton', background=[('active', HOVER_BG)], foreground=[('disabled', DISABLED)],
              arrowcolor=[('disabled', DISABLED)])
    for input_style in ('Input.TButton', 'Input.Primary.TButton', 'Input.TMenubutton'):
        style.configure(input_style, padding=(5, 2))
    style.configure('Method.Input.TMenubutton', background=PANEL_BG, anchor='w', padding=(5, 1, 5, 2))
    flat_menu_layout = [
        ('Menubutton.border', {'sticky': 'nswe', 'children': [
            ('Menubutton.padding', {'sticky': 'nswe', 'children': [
                ('Menubutton.label', {'sticky': 'nswe'}),
            ]}),
        ]}),
    ]
    style.layout('Prompt.TMenubutton', flat_menu_layout)
    style.configure('Prompt.TMenubutton', borderwidth=1, relief='raised', padding=(9, 2))
    style.map('Prompt.TMenubutton', bordercolor=[('active', GOLD)],
              darkcolor=[('active', GOLD)], lightcolor=[('active', GOLD)])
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
    style.configure('TScrollbar', background=BORDER, troughcolor=SECONDARY_BG, arrowcolor=MUTED)
    style.map('TScrollbar', background=[('active', HOVER_BG)])
    window.option_add('*TCombobox*Listbox.background', SECONDARY_BG)
    window.option_add('*TCombobox*Listbox.foreground', TEXT)
    window.option_add('*TCombobox*Listbox.selectBackground', HOVER_BG)
    window.option_add('*TCombobox*Listbox.selectForeground', TEXT)

    # Colour only the outer edge. Keep the existing padding, hover and disabled states.
    for role in ('TButton', 'Primary.TButton', 'TMenubutton', 'TEntry',
                 'TSpinbox', 'TCombobox'):
        edge = style.map(role, 'bordercolor')
        style.map(role, bordercolor=[('focus', '!disabled', '!active', GOLD_LIGHT), *edge])
        if role == 'TEntry':
            for option in ('lightcolor', 'darkcolor'):
                bevel = style.map(role, option)
                style.map(role, **{option: [('focus', '!disabled', style.lookup(role, option)), *bevel]})
        if role.endswith(('TButton', 'TMenubutton')):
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
