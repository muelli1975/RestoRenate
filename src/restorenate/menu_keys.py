"""Home/End in the two levels of the Windows prompt snippet menu only."""
import ctypes as C
from ctypes import wintypes as W


WH_MSGFILTER, MSGF_MENU, WM_KEYDOWN = -1, 2, 0x100
VK_END, VK_HOME = 0x23, 0x24
MN_GETHMENU, MN_SELECTITEM = 0x1E1, 0x1E5
MF_BYPOSITION, MF_HILITE = 0x400, 0x80
HOOK = C.WINFUNCTYPE(C.c_ssize_t, C.c_int, W.WPARAM, W.LPARAM)
VISIT = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
user = C.WinDLL("user32", use_last_error=True)
user.SetWindowsHookExW.argtypes = [C.c_int, HOOK, W.HINSTANCE, W.DWORD]
user.SetWindowsHookExW.restype = W.HANDLE
user.UnhookWindowsHookEx.argtypes = [W.HANDLE]
user.CallNextHookEx.argtypes = [W.HANDLE, C.c_int, W.WPARAM, W.LPARAM]
user.CallNextHookEx.restype = C.c_ssize_t
user.EnumThreadWindows.argtypes = [W.DWORD, VISIT, W.LPARAM]
user.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, C.c_int]
user.IsWindowVisible.argtypes = [W.HWND]
user.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
user.SendMessageW.restype = C.c_ssize_t
user.GetMenuItemCount.argtypes = [W.HMENU]
user.GetMenuState.argtypes = [W.HMENU, W.UINT, W.UINT]
user.GetMenuState.restype = W.UINT
user.GetSubMenu.argtypes = [W.HMENU, C.c_int]
user.GetSubMenu.restype = W.HMENU


def select_edge(thread, key):
    # Tk tracks these popups inside TrackPopupMenu, outside its key bindings.
    # Resolve the open leaf by parentage, independent of screen position.
    opened = {}

    @VISIT
    def visit(hwnd, _):
        name = C.create_unicode_buffer(32)
        if (user.IsWindowVisible(hwnd) and user.GetClassNameW(hwnd, name, len(name))
                and name.value == '#32768'):
            handle = user.SendMessageW(hwnd, MN_GETHMENU, 0, 0)
            if handle:
                opened[handle] = hwnd
        return True

    user.EnumThreadWindows(thread, visit, 0)
    if len(opened) not in (2, 3):
        return False
    children = {user.GetSubMenu(menu, i) for menu in opened
                for i in range(user.GetMenuItemCount(menu))}
    roots = opened.keys() - children
    if len(roots) != 1:
        return False
    menu = user.GetSubMenu(roots.pop(), 0)  # Snippets are the first cascade.
    if menu not in opened:
        return False
    if len(opened) == 3:
        leaves = [child for i in range(user.GetMenuItemCount(menu))
                  if (child := user.GetSubMenu(menu, i)) in opened]
        if len(leaves) != 1:
            return False
        menu = leaves[0]
    count = user.GetMenuItemCount(menu)
    if count <= 0:
        return False
    index = count - 1 if key == VK_END else 0
    # Only highlight. Never inject keystrokes or issue a menu command.
    user.SendMessageW(opened[menu], MN_SELECTITEM, index, 0)
    state = user.GetMenuState(menu, index, MF_BYPOSITION)
    return state != 0xFFFFFFFF and bool(state & MF_HILITE)


class SnippetKeys:
    def __init__(self, root, submenus):
        self.thread = C.windll.kernel32.GetCurrentThreadId()
        self.handle = None
        self.callback = HOOK(self.filter)
        for menu in submenus:
            menu.bind('<<MenuSelect>>', self.selected, add='+')
        root.bind('<<MenuSelect>>', self.stop, add='+')
        root.bind('<Destroy>', self.stop, add='+')

    def selected(self, event):
        if event.widget.index('active') is None:
            self.stop()
        elif not self.handle:
            self.handle = user.SetWindowsHookExW(WH_MSGFILTER, self.callback, None, self.thread)

    def stop(self, event=None):
        if self.handle and user.UnhookWindowsHookEx(self.handle):
            self.handle = None

    def filter(self, code, param, address):
        if code == MSGF_MENU and address:
            message = W.MSG.from_address(address)
            if (message.message == WM_KEYDOWN and message.wParam in (VK_HOME, VK_END)
                    and not any(user.GetKeyState(k) & 0x8000 for k in (0x10, 0x11, 0x12))
                    and select_edge(self.thread, message.wParam)):
                return 1
        return user.CallNextHookEx(None, code, param, address)
