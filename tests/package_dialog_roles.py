"""Check the actual dialog actions in a verified, unpacked Windows package."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
import tempfile
import time
import traceback
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui_display import info, scale, u

build = json.loads(Path("ui-package/build.json").read_text(encoding="utf-8-sig"))
exe = Path("ui-unpacked", build["executable"]).resolve()
assert __debug__ and build["app"]=="RestoRenate" and build["mode"]=="regular"
assert not os.getenv("GH_TOKEN") and not os.getenv("GITHUB_TOKEN")


def check(dpi, lang, folder):
    attempts, errors = [], []

    def audit(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.system"):
            attempts.append(event)
            raise AssertionError(event)

    sys.addaudithook(audit)
    internal = exe.parent / "_internal"
    sys.path.insert(0, str(internal))
    import tkinter as tk
    from tkinter import ttk
    from PIL import Image, ImageGrab
    import app, app_dialogs, crop_dialog, dialog_buttons, download_view
    import look_controls, preload_models, prompt_assistant, ui_standard

    for module in (app, app_dialogs, crop_dialog, dialog_buttons, download_view,
                   look_controls, preload_models, prompt_assistant, ui_standard):
        path = Path(module.__file__).resolve()
        assert path.parent==internal and path.read_bytes()==(Path(__file__).resolve().parents[1] / 'src/restorenate' / path.name).read_bytes(), path
    assert app.ROOT.resolve()==exe.parent
    app.SETTINGS = folder / "settings.json"
    app.SETTINGS.write_text(json.dumps(dict(language=lang, compute="cpu")))
    root = app.create_window()
    root.report_callback_exception = lambda *e: errors.append("".join(traceback.format_exception(*e)))
    records, discrepancies = [], []

    def wait(seconds=.06):
        end = time.monotonic()+seconds
        while True:
            root.update()
            assert not errors and not attempts, (errors,attempts)
            if time.monotonic()>=end:
                break
            time.sleep(.005)

    def children(parent):
        for widget in parent.winfo_children():
            if widget.winfo_viewable() and widget.winfo_toplevel() is parent.winfo_toplevel():
                yield widget
                yield from children(widget)

    def inspect(win, label, count):
        win.lift()
        wait(.15)
        assert win.winfo_viewable()
        buttons = [w for w in children(win) if isinstance(w,ttk.Button)]
        assert len(buttons)==count, (label, buttons)
        style = ttk.Style(root)
        for button in buttons:
            name = str(button.cget("text"))
            tag = (dpi,lang,label,name)
            assert name and isinstance(button,dialog_buttons.DialogButton), tag
            role = button.cget("style")
            assert style.layout(role)[0][0]=="Standard04.normal", (tag,role)
            assert button.bindtags()[0]=="Standard04Keys" and button.bindtags().count("Standard04Keys")==1, tag
            x,y = button.winfo_rootx(), button.winfo_rooty()
            w,h = button.winfo_width(), button.winfo_height()
            assert w>=button.winfo_reqwidth() and h>=button.winfo_reqheight(), (tag,w,h,button.winfo_reqwidth(),button.winfo_reqheight())
            assert 0<=x and 0<=y and x+w<=1920 and y+h<=1080, (tag,x,y,w,h)
            assert win.winfo_containing(x+w//2,y+h//2) is button, tag
            disabled = button.instate(["disabled"])
            def lines():
                wait(.065)
                with ImageGrab.grab((x,y,x+w,y+3)) as shot:
                    return [set(shot.crop((4,i,w-4,i+1)).getdata()) for i in range(3)]
            # Screen pixels are measured separately from the ttk style properties.
            assert u.SetCursorPos(x+w//2,y+h//2)
            wait(.04)
            if not disabled:
                until = time.monotonic()+.5
                while not button.instate(["active"]) and time.monotonic()<until:
                    wait(.01)
            pixels = lines()
            if disabled:
                assert pixels[0]=={(51,51,51)} and pixels[1]=={(24,24,24)}, (tag,pixels)
            else:
                assert pixels[:2]==[{(156,124,56)}]*2 and pixels[2]=={(40,40,40)}, (tag,pixels)
                # A jump to another application's window can take an extra
                # Windows mouse-leave polling interval. Time it separately.
                outside = label in ("message","question")
                dest = (1,1) if outside else (win.winfo_rootx()+3,win.winfo_rooty()+3)
                t0 = time.perf_counter()
                assert u.SetCursorPos(*dest)
                wait(.01)
                while button.instate(["active"]) and time.perf_counter()-t0<.6:
                    wait(.01)
                print("LEAVE MS",tag,outside,round(1000*(time.perf_counter()-t0)),button.state(),flush=True)
                if button.instate(["active"]):
                    discrepancies.append((tag,"hover retained",button.state(),win.winfo_pointerxy()))
                    assert u.SetCursorPos(win.winfo_rootx()+3,win.winfo_rooty()+3)
                    wait(.08)
                button.focus_force()
                pixels = lines()
                assert root.focus_get() is button, tag
                if pixels[0]!={(198,169,94),(24,24,24)} or pixels[1]!={(24,24,24)}:
                    discrepancies.append((tag,"focus",button.state(),pixels))
            assert (x,y,w,h)==(button.winfo_rootx(),button.winfo_rooty(),button.winfo_width(),button.winfo_height()), tag
            records.append((label,name,disabled))
        print("ACTIONS",dpi,lang,label,records[-count:],flush=True)

    def escape(win):
        win.focus_force()
        wait()
        win.event_generate("<Escape>")
        wait()
        assert not win.winfo_exists()

    def modal(cls, label, count, *args, **kwargs):
        def interact(win, other):
            assert win is other
            inspect(win,label,count)
            escape(win)
        with patch.object(cls, "wait_window", interact):
            assert not cls(root,*args,**kwargs).result

    try:
        gui = app.Application(root)
        root.deiconify()
        root.attributes("-alpha",1)
        wait(.55)
        assert gui.language==lang and u.GetDpiForWindow(ctypes.c_void_p(root.winfo_id()))==dpi
        prompt = gui.prompt.get("1.0","end-1c")
        cancel = app.translate("Abbrechen")
        modal(app_dialogs.ActionDialog,"message",1,"Test","Test","OK")
        modal(app_dialogs.ActionDialog,"question",2,"Test","Test","OK",cancel)
        modal(app_dialogs.ActionDialog,"entry",2,"Test","Test","OK",cancel,entry=True)
        modal(app.ResetSettingsDialog,"reset",2,"Test")
        modal(download_view.DownloadDialog,"download",2,[("Test",1024)],lang)
        modal(download_view.DownloadDialog,"install",2,[],lang)

        guide = look_controls.controls_dialog(root)
        inspect(guide,"help",1)
        escape(guide)
        source = folder / "Test.png"
        Image.new("RGB",(320,180),(141,90,51)).save(source)
        crop = crop_dialog.CropDialog(root,[source],{},source)
        assert crop.image is not None
        inspect(crop,"crop",4)
        escape(crop)
        assert crop.result is None
        assistant = prompt_assistant.PromptAssistant(gui,has_cuda=False)
        inspect(assistant,"assistant",3)
        escape(assistant)
        assert gui.prompt.get("1.0","end-1c")==prompt
        model = preload_models.PreloadDialog(root, exe.parent, app.CPU, False)
        model.select_all(False)
        inspect(model,"empty",4)
        assert model.submit.instate(["disabled"])
        model.select_all(True)
        inspect(model,"selected",4)
        assert not model.submit.instate(["disabled"])
        escape(model)
        assert model.result is None

        events = []
        progress = preload_models.PreloadProgress(root,lambda:events.append("cancel"),lambda:events.append("closed"))
        inspect(progress,"progress",2)
        progress.dismiss_button.invoke()
        wait()
        assert not events and progress.state()=="withdrawn" and progress.active
        answer = Queue()
        progress.ask("Test",1024,answer)
        inspect(progress,"extra",3)
        assert answer.empty()
        progress.cancel_button.invoke()
        progress.cancelling()
        inspect(progress,"stopping",2)
        assert progress.cancel_button.instate(["disabled"])
        progress.cancel_button.invoke()
        assert events==["cancel"] and answer.empty()
        progress.finish("Test",success=False)
        inspect(progress,"done",1)
        escape(progress)
        assert events==["cancel","closed"] and answer.empty()
        assert not root.grab_current() and not gui.action and not errors and not attempts, (errors,attempts)
        assert not discrepancies, discrepancies
        print("DIALOG ROLES OK",dpi,lang,len(records),sum(row[2] for row in records),build["exe_sha256"],flush=True)
    finally:
        root.destroy()


if __name__=="__main__":
    if len(sys.argv)==3:
        with tempfile.TemporaryDirectory() as folder:
            check(int(sys.argv[1]),sys.argv[2],Path(folder))
    else:
        def verify():
            with exe.open("rb") as stream:
                assert hashlib.file_digest(stream,"sha256").hexdigest()==build["exe_sha256"]
        verify()
        failed = []
        try:
            for dpi in (96,120,144):
                scale(dpi)
                assert info()[:2]==(1920,1080)
                for lang in ("de","en"):
                    status = subprocess.run([sys.executable,"-B","-u",__file__,str(dpi),lang],timeout=85)
                    if status.returncode:
                        failed.append((dpi,lang))
        finally:
            scale(96)
        verify()
        assert not failed, failed
