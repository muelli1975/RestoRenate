"""The visible layers stay cached while dragging, including at the viewport edges."""
from pathlib import Path
import sys
import tkinter as tk
from unittest.mock import patch

from PIL import Image, ImageChops, ImageOps, ImageTk
root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / '_internal' if (root / '_internal').is_dir() else root))
from comparison import Comparison, draw_divider

win = tk.Tk()
errors = []
win.report_callback_exception = lambda typ, value, tb: errors.append(value)
win.geometry('600x400')
view = Comparison(win)
view.pack(fill='both', expand=True)
win.update()
before = Image.new('RGB',(800,480),'#553325')
after = Image.new('RGB',(1600,960),'#204080')
try:
    view.show(before,after)
    win.update()
    for actual in (False,True):
        if actual:
            view.full_size()
        win.update()
        for active_look in (False,True):
            with patch('comparison.apply_look', side_effect=lambda image, look: ImageOps.invert(image)) as grade:
                view.preview_look(after if active_look else None, 'test' if active_look else None)
                win.update()
                initial_calls = grade.call_count
                for fraction in (0, .5, .505, 1, .2, .8, .5, .49, .505):
                    view.fraction = fraction
                    with patch.object(Image.Image,'resize',side_effect=AssertionError('Resized on drag')):
                        view.schedule()
                        win.update()
                    x,y,w,h = view.geometry()
                    left, top = max(x,0), max(y,0)
                    right, bottom = min(x+w,view.winfo_width()), min(y+h,view.winfo_height())
                    divider = round(x+w*fraction)
                    split = max(left,min(right,divider)) - left
                    expected = Image.new('RGB',(right-left,bottom-top),before.getpixel((0,0)))
                    color = after.getpixel((0,0))
                    if active_look:
                        color = tuple(255-c for c in color)
                    expected.paste(color,(split,0,expected.width,expected.height))
                    if left<=divider<=right:
                        draw_divider(expected,min(divider,right-1)-left)
                    actual_pixels = ImageTk.getimage(view.rendered).convert('RGB')
                    assert ImageChops.difference(actual_pixels,expected).getbbox() is None
                assert grade.call_count == initial_calls
                view.preview_look(None, None)
                win.update()
    replacement = Image.new('RGB',after.size,'magenta')
    view.show(before,replacement)
    view.fraction=0
    win.update()
    assert ImageTk.getimage(view.rendered).getpixel((150,100))[:3] == (255,0,255)
    assert not errors, errors
finally:
    win.destroy()
