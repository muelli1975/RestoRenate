"""Open the installed guide in German and English at each supported layout width."""
from pathlib import Path
import sys
import tkinter as tk

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from language import configure_language, translate
from look_controls import GUIDE_COLUMNS, controls_dialog

root = tk.Tk()
root.update()
try:
    for language in ('de', 'en'):
        configure_language(language)
        guide = controls_dialog(root)
        root.update()
        assert guide.title() == translate('Bedienhilfe')
        panels = next(child for child in guide.winfo_children() if hasattr(child, 'rows'))
        assert panels.canvas.winfo_viewable()
        bottom = max(w.winfo_rooty() + w.winfo_height() for w, _ in panels.labels)
        assert panels.canvas.winfo_rooty() + panels.canvas.winfo_height() - bottom <= panels.px(18)
        guide.maxsize(max(guide.maxsize()[0], panels.px(1400)), guide.maxsize()[1])
        for width, columns in ((1340, 3), (976, 2), (540, 1)):
            guide.geometry(f'{panels.px(width)}x400+0+0')
            root.update()
            assert panels.columns == columns, (panels.columns, columns, guide.geometry())
            assert len(panels.rows) == sum(len(rows) for block in GUIDE_COLUMNS for _, rows in block)
            for label, source in panels.labels:
                assert label.winfo_ismapped() and label.cget('text') == translate(source)
                assert label.winfo_width() >= label.winfo_reqwidth(), (source, width, language)
            assert all(int(key.grid_info()['pady']) >= 2 for key, _ in panels.rows)
        assert panels.scrollbar.winfo_ismapped()
        panels.canvas.yview_moveto(1)
        root.update()
        assert panels.canvas.yview()[1] == 1
        guide.destroy()
finally:
    root.destroy()
