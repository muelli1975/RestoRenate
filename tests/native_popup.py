"""Capture a posted native Windows menu before dismissing it with Escape."""
import ctypes
from ctypes import wintypes
from queue import Queue
from threading import Thread
from time import monotonic, sleep

from PIL import ImageChops, ImageGrab


def capture_popup(menu, destination, headings=(), *, hover_index=None, hint_seen=None):
    user32 = ctypes.windll.user32
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    result = Queue()
    heading_centers = [(menu.yposition(index) + menu.yposition(index + 1)) // 2 for index in headings]
    hover_y = (menu.yposition(hover_index) + menu.yposition(hover_index + 1)) // 2 if hover_index is not None else None
    user32.SetCursorPos(0, 0)

    def capture():
        try:
            deadline = monotonic() + 4
            while monotonic() < deadline:
                popup = user32.FindWindowW('#32768', None)
                if popup and user32.IsWindowVisible(popup):
                    sleep(0.25)  # Let Windows finish animating the native popup.
                    bounds = wintypes.RECT()
                    if user32.GetWindowRect(popup, ctypes.byref(bounds)):
                        box = bounds.left, bounds.top, bounds.right, bounds.bottom
                        with ImageGrab.grab(box) as screenshot:
                            screenshot.save(destination)
                            for y in heading_centers:
                                user32.SetCursorPos(bounds.left + screenshot.width // 2, bounds.top + y)
                                sleep(0.15)
                                with ImageGrab.grab(box) as hovered:
                                    assert not ImageChops.difference(screenshot, hovered).getbbox(), (destination, y)
                            if hover_y is not None:
                                user32.SetCursorPos(bounds.left + screenshot.width // 2, bounds.top + hover_y)
                                assert hint_seen.wait(3), 'No description appeared for the highlighted model'
                            result.put(screenshot.width)
                            return
                sleep(0.03)
            result.put(AssertionError('Native menu did not appear'))
        except Exception as error:
            result.put(error)
        finally:
            user32.keybd_event(0x1B, 0, 0, 0)  # Escape closes TrackPopupMenu.
            user32.keybd_event(0x1B, 0, 2, 0)

    Thread(target=capture, daemon=True).start()
    menu.post(32, 32)
    width = result.get(timeout=10)
    if isinstance(width, Exception):
        raise width
    return width
