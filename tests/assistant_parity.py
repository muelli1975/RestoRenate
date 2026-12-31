"""Compare actual packaged menus and assistant sessions with a deterministic offline backend."""
import faulthandler
import json
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

faulthandler.dump_traceback_later(50, exit=True)
root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / "_internal"))

def offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.system"):
        raise AssertionError("Unexpected external operation in assistant test")

sys.addaudithook(offline)
import app
from export_metadata import APP_VERSION
from methods import DEFAULT_METHOD
from portable_paths import ROOT

assert root == ROOT.resolve() and APP_VERSION == sys.argv[2]
reference = Path("assistant-1.7.json")
results = {}
with TemporaryDirectory() as temp, patch.object(app, "SETTINGS", Path(temp)/"settings.json"):
    win = app.create_window()
    ui = app.Application(win)
    win.deiconify()
    win.update()
    try:
        for language in ("de", "en"):
            print("ASSISTANT START", APP_VERSION, language, flush=True)
            ui.change_language(language)
            ui.method.set(app.translate(app.METHODS[DEFAULT_METHOD]))
            ui.choose_method()
            ui.refresh_prompt_menu()
            name = "Restaurieren und kolorieren 1"
            ui.prompt_menu.root.invoke(app.translate(name))
            win.update()
            preset = ui.preset.get()
            original = ui.prompt.get("1.0", "end-1c")
            assert preset == app.translate(name) and original == app.PRESETS[name]
            with patch.object(app, "nvidia_driver_available", return_value=False):
                ui.assistant_button.invoke()
            win.update()
            dialog = ui.assistant
            assert dialog.winfo_viewable() and dialog.draft.get("1.0","end-1c")==original
            prompts = []
            def fake(setup, key, custom, cuda, context, cancel, *, gpu):
                assert key == "gemma" and not cuda
                prompts.append(dict(context))
                return "Keep the cyclist. " + context["request"]

            # The postcommand creates the entries on demand in both versions.
            # Windows waits for a physical mouse click inside Menu.post().
            # Run the registered callback and invoke the same menu entry.
            menu = dialog.model_menu
            menu.tk.call(menu.cget("postcommand"))
            menu.invoke("Gemma 4 E4B")
            assert dialog.key == "gemma"
            title = dialog.title()
            send = dialog.send.cget("text")
            with patch("prompt_assistant.generate", side_effect=fake), patch("prompt_assistant.download_view.confirm", return_value=True):
                for request in ("Use soft daylight.", "Use softer shadows."):
                    dialog.brief.insert("1.0", request)
                    dialog.send.invoke()
                    assert dialog.busy and dialog.device.instate(["disabled"])
                    until = time.monotonic() + 10
                    while dialog.busy and time.monotonic() < until:
                        win.update()
                        time.sleep(.02)
                    assert not dialog.busy and dialog.send.cget("text") == send
                    assert dialog.draft.get("1.0","end-1c") == "Keep the cyclist. " + request
                    assert ui.prompt.get("1.0","end-1c") == original
            assert len(prompts) == 2 and prompts[0]["current_prompt"] == original
            assert prompts[1]["previous_request"] == "Use soft daylight."
            assert prompts[1]["current_prompt"] == "Keep the cyclist. Use soft daylight."
            dialog.apply.invoke()
            win.update()
            out = ui.prompt.get("1.0","end-1c")
            assert not dialog.winfo_exists() and ui.action is None and out == "Keep the cyclist. Use softer shadows."
            results[language] = dict(preset=preset, title=title, send=send, contexts=prompts, result=out, selection=ui.preset.get())
            print("ASSISTANT", APP_VERSION, language, title, send, len(prompts), flush=True)
    finally:
        win.destroy()

if APP_VERSION == "1.7":
    with reference.open("x", encoding="utf-8") as f:
        json.dump(results, f)
else:
    previous = json.loads(reference.read_text(encoding="utf-8"))
    for lang in results:
        for key in results[lang]:
            assert results[lang][key] == previous[lang][key], (lang, key, results[lang][key], previous[lang][key])
    print("ASSISTANT PARITY 1.7 / 1.8 de en passed with simulated generation")
