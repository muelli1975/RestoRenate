"""Stereo-Tools colors and TransCora widget states for the photo app."""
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


def style_method_scrollbar(combobox):
    style_name = 'Method.Vertical.TScrollbar'
    style = ttk.Style(combobox)
    style.layout(style_name, [
        ('Vertical.Scrollbar.trough', {'sticky': 'ns', 'children': [
            ('Vertical.Scrollbar.thumb', {'sticky': 'nswe'}),
        ]}),
    ])
    style.configure(style_name, troughcolor=PANEL_BG, bordercolor=PANEL_BG,
                    background='#666666', lightcolor='#666666', darkcolor='#666666',
                    arrowsize=11)
    thumb_colors = [('pressed', '#929292'), ('active', '#7c7c7c')]
    style.map(style_name, background=thumb_colors, lightcolor=thumb_colors, darkcolor=thumb_colors)

    # The combobox uses a separate ttk scrollbar inside its popup.
    popup = combobox.tk.call('ttk::combobox::PopdownWindow', str(combobox))
    combobox.tk.call(f'{popup}.f.sb', 'configure', '-style', style_name)


def apply_theme(window):
    ctk.set_appearance_mode('dark')
    style = ttk.Style(window)
    style.theme_use('clam')
    style.configure('.', background=APP_BG, foreground=TEXT, font=('Segoe UI', 10),
                    bordercolor=BORDER, darkcolor=BORDER, lightcolor=BORDER, focuscolor=GOLD_LIGHT)
    style.configure('TButton', background=SECONDARY_BG, foreground=TEXT, padding=(9, 5), focusthickness=1)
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
    style.layout('Prompt.TMenubutton', [
        ('Menubutton.border', {'sticky': 'nswe', 'children': [
            ('Menubutton.padding', {'sticky': 'nswe', 'children': [
                ('Menubutton.label', {'sticky': 'nswe'}),
            ]}),
        ]}),
    ])
    style.configure('Prompt.TMenubutton', borderwidth=1, relief='raised', padding=(9, 2))
    style.map('Prompt.TMenubutton', bordercolor=[('active', GOLD), ('focus', GOLD_LIGHT)],
              darkcolor=[('active', GOLD), ('focus', GOLD_LIGHT)],
              lightcolor=[('active', GOLD), ('focus', GOLD_LIGHT)])
    style.configure('TEntry', fieldbackground=SECONDARY_BG, foreground=TEXT, insertcolor=TEXT)
    style.map('TEntry', fieldbackground=[('disabled', SECONDARY_BG), ('readonly', SECONDARY_BG)],
              foreground=[('disabled', DISABLED), ('readonly', TEXT)])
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
