"""Small Windows input adapter. These functions never activate another window."""
import ctypes
import sys

# Fixed-width types are intentional: Win32 LONG and DWORD are 32-bit even on
# 64-bit Windows. ULONG_PTR, by contrast, is pointer-sized.
DWORD = ctypes.c_uint32
WORD = ctypes.c_uint16
LONG = ctypes.c_int32
ULONG_PTR = ctypes.c_size_t

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', LONG), ('dy', LONG), ('mouseData', DWORD),
                ('dwFlags', DWORD), ('time', DWORD), ('dwExtraInfo', ULONG_PTR)]

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', WORD), ('wScan', WORD), ('dwFlags', DWORD),
                ('time', DWORD), ('dwExtraInfo', ULONG_PTR)]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg', DWORD), ('wParamL', WORD), ('wParamH', WORD)]

class _INPUT_UNION(ctypes.Union):
    _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT), ('hi', HARDWAREINPUT)]

class INPUT(ctypes.Structure):
    _fields_ = [('type', DWORD), ('data', _INPUT_UNION)]


def _user32():
    if sys.platform != 'win32':
        return None
    lib = ctypes.WinDLL('user32', use_last_error=True)
    lib.GetForegroundWindow.restype = ctypes.c_void_p
    lib.GetAsyncKeyState.argtypes = [ctypes.c_int]
    lib.GetAsyncKeyState.restype = ctypes.c_short
    lib.SendInput.argtypes = [ctypes.c_uint, ctypes.POINTER(INPUT), ctypes.c_int]
    lib.SendInput.restype = ctypes.c_uint
    return lib


def foreground_window():
    lib = _user32()
    return lib.GetForegroundWindow() if lib else None


def send_paste(expected_window, lib=None):
    """Attempt Ctrl+V only if the original foreground window is still active.

    Return (sent, reason). A sent keystroke doesn't guarantee a target accepted
    the paste. A focus change can still race between the check and SendInput.
    """
    lib = lib or _user32()
    if lib is None:
        return False, 'Automatic paste requires Windows.'
    if not expected_window or lib.GetForegroundWindow() != expected_window:
        return False, 'The active window changed; paste the copied text manually.'
    # Avoid changing the meaning of Ctrl+V when another modifier or V is held.
    if any(lib.GetAsyncKeyState(key) & 0x8000 for key in (0x10, 0x11, 0x12, 0x5B, 0x5C, 0x56)):
        return False, 'Release modifier keys, then paste the copied text manually.'
    def event(vk, flags=0):
        return INPUT(1, _INPUT_UNION(ki=KEYBDINPUT(vk, 0, flags, 0, 0)))
    inputs = (INPUT * 4)(event(0x11), event(0x56), event(0x56, 2), event(0x11, 2))
    sent = lib.SendInput(len(inputs), inputs, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        # A partial call may have injected a key-down without its matching
        # key-up. Best-effort release both keys, even if only Ctrl was sent.
        # This cannot guarantee recovery when Windows blocks injected input.
        if sent:
            releases = (INPUT * 2)(event(0x56, 2), event(0x11, 2))
            released = lib.SendInput(len(releases), releases, ctypes.sizeof(INPUT))
            if released != len(releases):
                return False, ('Windows only accepted part of the paste and key release failed. '
                               'Check for stuck keys and whether text was pasted; text remains on the clipboard.')
            return False, ('Windows only accepted part of the paste. Check whether text was pasted '
                           'before pasting again; text remains on the clipboard.')
        return False, 'Windows did not accept the paste keystrokes; paste the copied text manually.'
    return True, ''
