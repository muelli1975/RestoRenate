"""Profile only the code in already verified, extracted Windows packages."""
import cProfile
from pathlib import Path
import pstats
import sys
from tempfile import TemporaryDirectory
import time

root = Path(sys.argv[1]).resolve()
internal = root / "_internal"
sys.path.insert(0, str(internal))


def offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        raise AssertionError("Unexpected network request in the help dialog")


sys.addaudithook(offline)
import app
import look_controls

assert Path(sys.executable).resolve().is_relative_to(root)
for module in (app, look_controls):
    assert Path(module.__file__).resolve().parent == internal


def settle():
    for _ in range(12):
        window.update()
        time.sleep(.025)
    assert not errors, errors


with TemporaryDirectory() as folder:
    app.SETTINGS = Path(folder)/"settings.json"
    app.SETTINGS.write_text('{"compute":"cpu","language":"de"}')
    window = app.create_window()
    errors = []
    window.report_callback_exception = lambda typ, value, tb: errors.append(value)
    try:
        ui = app.Application(window)
        window.deiconify()
        window.attributes("-alpha", 1)
        settle()
        for i in range(2):
            trace = cProfile.Profile()
            before = time.perf_counter()
            trace.runcall(look_controls.open_controls, ui)
            elapsed = time.perf_counter() - before
            settle()
            dialog = ui.controls_help
            assert dialog.winfo_viewable() and dialog.title() == "Bedienhilfe"
            print("HELP PROFILE", window.title(), i, round(elapsed, 4), dialog.winfo_geometry())
            stats = pstats.Stats(trace).strip_dirs()
            stats.sort_stats("tottime").print_stats(15)
            stats.sort_stats("cumtime").print_stats(24)
            dialog.event_generate("<Escape>")
            settle()
            assert not dialog.winfo_exists()
    finally:
        window.destroy()
    assert not errors, errors
