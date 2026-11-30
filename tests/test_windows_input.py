import ctypes
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import windows_input as w

class FakeUser32:
    def __init__(self, foreground=10, held=(), sent=4):
        self.foreground, self.held, self.sent, self.calls = foreground, held, sent, []
    def GetForegroundWindow(self): return self.foreground
    def GetAsyncKeyState(self, vk): return 0x8000 if vk in self.held else 0
    def SendInput(self, count, events, size):
        self.calls.append((count, [(x.data.ki.wVk, x.data.ki.dwFlags) for x in events], size))
        return self.sent.pop(0) if isinstance(self.sent, list) else self.sent

class TestWindowsInput(unittest.TestCase):
    def test_input_has_windows_abi_size(self):
        self.assertEqual(ctypes.sizeof(w.INPUT), 40 if ctypes.sizeof(ctypes.c_void_p)==8 else 28)
    def test_sequence(self):
        api=FakeUser32(); self.assertEqual(w.send_paste(10, api), (True,''))
        self.assertEqual(api.calls[0][1],[(0x11,0),(0x56,0),(0x56,2),(0x11,2)])
    def test_foreground_change_does_not_inject(self):
        api=FakeUser32(foreground=20); self.assertFalse(w.send_paste(10,api)[0]); self.assertEqual(api.calls,[])
    def test_no_known_foreground_does_not_inject(self):
        api=FakeUser32(); self.assertFalse(w.send_paste(None,api)[0]); self.assertEqual(api.calls,[])
    def test_modifiers_do_not_inject(self):
        api=FakeUser32(held=(0x12,)); self.assertFalse(w.send_paste(10,api)[0]); self.assertEqual(api.calls,[])
    def test_partial_input_reports_failure(self):
        api=FakeUser32(sent=0); self.assertFalse(w.send_paste(10,api)[0]); self.assertEqual(len(api.calls),1)
    def test_partial_input_releases_both_keys(self):
        for sent_count in (1,2,3):
            with self.subTest(sent_count=sent_count):
                api=FakeUser32(sent=[sent_count,2]); success, message=w.send_paste(10,api)
                self.assertFalse(success)
                self.assertEqual(api.calls[1][1],[(0x56,2),(0x11,2)])
                self.assertIn('Check whether text was pasted',message)
    def test_failed_recovery_warns_about_stuck_keys(self):
        api=FakeUser32(sent=[1,0]); success,message=w.send_paste(10,api)
        self.assertFalse(success); self.assertIn('stuck keys',message)
if __name__=='__main__': unittest.main()
