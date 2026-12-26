"""Check the thin focus border, native fallback states and the distinct seed border."""
from tkinter import ttk

from theme import BORDER, GOLD_LIGHT


FIELD_STYLES = ('TEntry', 'TSpinbox', 'TCombobox')
BORDER_OPTIONS = ('bordercolor', 'lightcolor', 'darkcolor')


def field_focus_maps(window):
    style = ttk.Style(window)
    return {field: {option: style.map(field, option) for option in BORDER_OPTIONS}
            for field in FIELD_STYLES}


def check_field_focus(gui, native_maps):
    window = gui.window
    maps = field_focus_maps(window)
    style = ttk.Style(window)
    for field in FIELD_STYLES:
        for option in BORDER_OPTIONS:
            # Preserve the platform rules behind the application focus overrides.
            rules = maps[field][option]
            extra = 1 if field == 'TEntry' or option == 'bordercolor' else 0
            assert rules[extra:] == native_maps[field][option], (field, option, rules)
    for field in (*FIELD_STYLES, 'Path.TEntry', 'Prompt.Input.TMenubutton'):
        assert style.lookup(field, 'bordercolor', ('focus',)) == GOLD_LIGHT, field
        assert style.lookup(field, 'bordercolor', ('focus', 'disabled')) != GOLD_LIGHT, field
        for option in ('lightcolor', 'darkcolor'):
            assert style.lookup(field, option, ('focus',)) != GOLD_LIGHT, (field, option)

    seed_style = gui.seed_entry.cget('style')
    for option in BORDER_OPTIONS:
        assert style.lookup(seed_style, option, ('focus',)) == GOLD_LIGHT
        assert style.lookup(seed_style, option, ('focus', 'disabled')) == BORDER
        assert style.lookup(seed_style, option) == BORDER
    assert gui.prompt.cget('highlightcolor') == GOLD_LIGHT
    assert gui.prompt.cget('highlightbackground') == BORDER
