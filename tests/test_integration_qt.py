"""Run the real Qt event loop with simulated audio and keyboard devices.

Optional: set TENERIFE_TEST_MODEL to an extracted Parakeet directory with
an en.wav under test_wavs to exercise real local speech recognition too.
"""
import importlib.util
import os
import sys
import threading
import time
import types
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
HAS_QT = importlib.util.find_spec('PySide6') is not None
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

@unittest.skipUnless(HAS_QT, 'PySide6 is required for the event-loop test')
class FlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.qapp = QApplication.instance() or QApplication([])

    def setUp(self):
        # Qt, threads, clipboard, and app controller are real. Native hardware,
        # hotkey hook, and Windows injection are controlled test doubles.
        self.qapp.clipboard().clear()
        self.sd = types.ModuleType('sounddevice')
        self.sd.PortAudioError = RuntimeError
        self.sd.check_input_settings = lambda **kwargs: None
        self.streams = []
        test = self
        class InputStream:
            def __init__(self, **kwargs):
                self.callback = kwargs['callback']; self.closed = False
                test.streams.append(self)
            def start(self):
                self.callback(test.audio.reshape(-1, 1), len(test.audio), None,
                              types.SimpleNamespace(input_overflow=False))
            def stop(self): pass
            def close(self): self.closed = True
        self.sd.InputStream = InputStream
        self.keyboard = types.SimpleNamespace(
            Key=types.SimpleNamespace(f8='F8'),
            Listener=lambda **kwargs: types.SimpleNamespace(start=lambda:None, stop=lambda:None))
        sys.modules['sounddevice'] = self.sd
        sys.modules['pynput'] = types.SimpleNamespace(keyboard=self.keyboard)
        if 'sherpa_onnx' not in sys.modules:
            try: importlib.import_module('sherpa_onnx')
            except ImportError: sys.modules['sherpa_onnx'] = types.ModuleType('sherpa_onnx')
        import app
        self.app = app
        self.injected = []
        self.fg = 123
        self.patches = [mock.patch.object(app, 'sd', self.sd), mock.patch.object(app, 'keyboard', self.keyboard),
                        mock.patch.object(app.windows_input, 'foreground_window', side_effect=lambda:self.fg),
                        mock.patch.object(app.windows_input, 'send_paste', side_effect=self.send_paste)]
        for patch in self.patches: patch.start()
        self.audio = np.ones(8000, dtype=np.float32)
        self.init_patch = mock.patch.object(app.App, 'load_model', lambda _: None)
        self.init_patch.start()
        self.window = app.App()
        self.window.mode = 'hold'
        self.window.mode_actions['hold'].setChecked(True)
        self.window.busy = False
        class FakeRecognizer:
            def create_stream(self):
                return types.SimpleNamespace(accept_waveform=lambda rate, audio:None,
                                             result=types.SimpleNamespace(text='testing full flow'))
            def decode_stream(self, stream): pass
        self.window.model = FakeRecognizer()

    def send_paste(self, target):
        if target != self.fg: return False, 'Focus changed'
        self.injected.append(target)
        return True, ''

    def pump_until(self, condition, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.qapp.processEvents()
            if condition(): return
            time.sleep(.005)
        self.fail('Timed out waiting for application event')

    def hotkey_press(self):
        t = threading.Thread(target=self.window.on_press,args=(self.keyboard.Key.f8,)); t.start(); t.join()

    def hotkey_release(self):
        t = threading.Thread(target=self.window.on_release,args=(self.keyboard.Key.f8,)); t.start(); t.join()

    def test_hotkey_record_transcribe_clipboard_and_paste(self):
        self.hotkey_press(); self.pump_until(lambda:self.window.recording)
        self.hotkey_release(); self.pump_until(lambda:bool(self.injected))
        self.assertEqual(self.qapp.clipboard().text(), 'testing full flow')
        self.assertEqual(self.injected, [123]); self.assertTrue(self.streams[0].closed)
        self.assertFalse(self.window.busy)

    def test_toggle_press_release_stays_recording_until_second_press(self):
        self.window.mode='toggle'
        self.hotkey_press(); self.hotkey_release()
        self.pump_until(lambda:self.window.recording)
        self.qapp.processEvents()
        self.assertTrue(self.window.recording)
        self.hotkey_press(); self.hotkey_release()
        self.pump_until(lambda:bool(self.injected))
        self.assertFalse(self.window.recording)
        self.assertEqual(self.qapp.clipboard().text(), 'testing full flow')

    def test_toggle_ignores_repeat_press_while_key_is_down(self):
        self.window.mode='toggle'
        self.hotkey_press(); self.hotkey_press()
        self.pump_until(lambda:self.window.recording)
        self.assertEqual(len(self.streams),1)
        self.hotkey_release(); self.qapp.processEvents()
        self.assertTrue(self.window.recording)
        self.hotkey_press(); self.hotkey_release()
        self.pump_until(lambda:bool(self.injected))

    def test_mode_selection_is_saved(self):
        self.window.change_mode(self.window.mode_actions['toggle'])
        self.assertEqual(self.window.mode, 'toggle')
        self.assertEqual(self.window.settings.value('mode'), 'toggle')
        self.window.settings.remove('mode')

    def test_companion_selection_and_hidden_size(self):
        actions = {action.data(): action for action in self.window.companion_group.actions()}
        self.window.change_companion(actions['capybara'])
        self.assertEqual(self.window.settings.value('companion'), 'capybara')
        self.assertEqual(self.window.companion.choice, 'capybara')
        self.assertTrue(self.window.companion.timer.isActive())
        self.assertFalse(self.window.companion.sheet.isNull())
        self.window.change_companion(actions['none'])
        self.assertEqual(self.window.width(), 224)
        self.assertFalse(self.window.companion.timer.isActive())
        self.window.change_companion(actions['capybara'])
        self.assertEqual(self.window.width(), 296)
        self.assertTrue(self.window.companion.timer.isActive())
        self.window.settings.remove('companion')

    def test_capybara_changes_pose_with_state(self):
        companion=self.window.companion
        self.assertEqual(len(companion.sprites),4)
        self.assertTrue(all(not frame.isNull() for frame in companion.sprites))
        companion.set_state('listening')
        self.assertEqual(companion.animation_frame(),1)
        for _ in range(10): companion.tick()
        self.assertEqual(companion.animation_frame(),1)
        companion.set_state('transcribing')
        self.assertEqual(companion.animation_frame(),3)
        companion.set_state('ready')
        self.assertEqual(companion.animation_frame(),0)

    def test_animals_listen_and_react_to_recorded_audio(self):
        actions={action.data():action for action in self.window.companion_group.actions()}
        for name in ('cat','corgi'):
            self.window.change_companion(actions[name])
            self.assertEqual(len(self.window.companion.animals[name]),4)
            self.assertTrue(all(not frame.isNull() for frame in self.window.companion.animals[name]))
        self.window.change_companion(actions['cat'])
        self.hotkey_press(); self.pump_until(lambda:self.window.recording)
        for _ in range(4):
            self.streams[0].callback(np.full((512,1),.2,dtype=np.float32),512,None,types.SimpleNamespace(input_overflow=False))
        self.pump_until(lambda:self.window.companion.level>.2)
        self.assertEqual(self.window.companion.animation_frame(),2)
        self.hotkey_release(); self.pump_until(lambda:bool(self.injected))
        self.window.settings.remove('companion')

    def test_indicator_visibility_follows_recording(self):
        self.window.show_status(self.window.ready_text())
        self.assertTrue(self.window.isVisible())
        self.pump_until(lambda:self.window.compact,timeout=3)

    def test_notch_controls_start_stop_and_change_settings(self):
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        self.window.show_status(self.window.ready_text())
        self.pump_until(lambda:self.window.compact,timeout=3)
        QTest.mouseClick(self.window.pill,Qt.LeftButton)
        self.assertTrue(self.window.controls_open)
        self.assertFalse(self.window.drawer.isHidden())
        self.assertEqual(self.window.speak_button.text(),'Start speaking')
        self.window.mode_combo.setCurrentIndex(self.window.mode_combo.findData('toggle'))
        self.assertEqual(self.window.mode,'toggle')
        self.window.mode_combo.setCurrentIndex(self.window.mode_combo.findData('hold'))
        self.assertEqual(self.window.mode,'hold')
        self.window.animal_combo.setCurrentIndex(self.window.animal_combo.findData('cat'))
        self.assertEqual(self.window.companion.choice,'cat')
        QTest.mouseClick(self.window.speak_button,Qt.LeftButton)
        self.pump_until(lambda:self.window.recording)
        self.assertFalse(self.window.controls_open)
        self.assertEqual(self.window.capture_target,123)
        QTest.mouseClick(self.window.pill,Qt.LeftButton)
        self.assertEqual(self.window.speak_button.text(),'Stop recording')
        QTest.mouseClick(self.window.speak_button,Qt.LeftButton)
        self.pump_until(lambda:bool(self.injected))
        self.assertEqual(self.qapp.clipboard().text(),'testing full flow')
        self.window.settings.remove('mode'); self.window.settings.remove('companion')

    def test_brief_listening_notch_shrinks_then_restores(self):
        self.hotkey_press(); self.pump_until(lambda:self.window.recording)
        self.assertFalse(self.window.compact)
        self.pump_until(lambda:self.window.compact,timeout=3)
        self.assertTrue(self.window.isVisible())
        self.assertFalse(self.window.pill.isHidden())
        self.assertTrue(self.window.label.isHidden())
        self.assertEqual(self.window.pill.width(),72)
        self.assertEqual(self.window.width(),144)
        self.window.show_status('Transcribing…')
        self.assertFalse(self.window.compact)
        self.assertFalse(self.window.pill.isHidden())
        self.assertEqual(self.window.width(),296)
        self.hotkey_release(); self.pump_until(lambda:bool(self.injected))

    def test_compact_listening_without_companion_shows_tiny_notch(self):
        actions={a.data():a for a in self.window.companion_group.actions()}
        self.window.change_companion(actions['none'])
        self.hotkey_press(); self.pump_until(lambda:self.window.recording)
        self.window.compact_indicator()
        self.assertTrue(self.window.isVisible())
        self.assertEqual(self.window.width(),72)
        self.window.change_companion(actions['capybara'])
        self.assertTrue(self.window.isVisible())
        self.hotkey_release(); self.pump_until(lambda:bool(self.injected))
        self.window.settings.remove('companion')

    def test_errors_show_oops_with_reason(self):
        for original,display in [('●   No speech detected','Oops! No speech'),
                                 ('●   Recording too short','Oops! Too short'),
                                 ('●   Transcription failed','Oops! Try again')]:
            self.window.show_status(original)
            self.assertEqual(self.window.label.text(),display)
            self.assertEqual(self.window.label.toolTip(),original)
            self.assertEqual(self.window.companion.state,'error')
            self.assertTrue(self.window.isVisible())
        self.hotkey_press(); self.pump_until(lambda:self.window.recording)
        self.assertTrue(self.window.isVisible())
        self.window.show_status('Transcribing…')
        self.assertTrue(self.window.isVisible())
        self.hotkey_release(); self.pump_until(lambda:bool(self.injected))
        self.window.show_status(self.window.ready_text())
        self.assertTrue(self.window.isVisible())

    def test_companion_reflects_recording_and_transcription_states(self):
        self.hotkey_press(); self.pump_until(lambda:self.window.recording)
        self.assertEqual(self.window.companion.state, 'listening')
        self.window.show_status('Transcribing…')
        self.assertEqual(self.window.companion.state, 'transcribing')
        self.hotkey_release(); self.pump_until(lambda:bool(self.injected))
        self.window.show_status(self.window.ready_text())
        self.assertEqual(self.window.companion.state, 'ready')

    def test_switch_mode_during_recording_is_rejected(self):
        self.hotkey_press(); self.pump_until(lambda:self.window.recording)
        self.window.change_mode(self.window.mode_actions['toggle'])
        self.assertEqual(self.window.mode,'hold')
        self.hotkey_release(); self.pump_until(lambda:bool(self.injected))

    def test_focus_change_copies_without_pasting(self):
        self.hotkey_press(); self.pump_until(lambda:self.window.recording)
        self.fg=456; self.hotkey_release()
        self.pump_until(lambda:self.qapp.clipboard().text()=='testing full flow')
        self.assertEqual(self.injected, [])

    def test_queued_result_blocks_new_recording(self):
        # Delay pumping Qt after decode to leave the signal queued.
        self.hotkey_press(); self.pump_until(lambda:self.window.recording)
        self.hotkey_release(); self.qapp.processEvents()
        time.sleep(.1)
        self.assertTrue(self.window.busy, 'A new recording must wait for queued result delivery')
        self.pump_until(lambda:bool(self.injected)); self.assertFalse(self.window.busy)

    def test_status_reset_does_not_override_active_recording(self):
        self.window.recording=True; self.window.busy=False
        self.window.reset_status()
        self.assertNotIn('Hold F8', self.window.label.text())

    def test_clipboard_error_releases_busy(self):
        self.window.busy=True
        with mock.patch.object(self.app.QApplication, 'clipboard', side_effect=RuntimeError('clipboard unavailable')):
            self.window.paste_text('text', 123)
        self.assertFalse(self.window.busy)
        self.assertIn('Oops', self.window.label.text())

    @unittest.skipUnless(os.getenv('TENERIFE_TEST_MODEL'), 'Set TENERIFE_TEST_MODEL for real speech inference')
    def test_real_model_through_full_controller(self):
        import sherpa_onnx
        p=Path(os.environ['TENERIFE_TEST_MODEL'])
        self.window.model=sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(p/'encoder.int8.onnx'), decoder=str(p/'decoder.int8.onnx'),
            joiner=str(p/'joiner.int8.onnx'), tokens=str(p/'tokens.txt'),
            num_threads=4, sample_rate=16000, feature_dim=80, model_type='nemo_transducer', provider='cpu')
        with wave.open(str(p/'test_wavs'/'en.wav')) as f:
            self.audio=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(np.float32)/32768
            source_rate=f.getframerate()
        from scipy.signal import resample_poly
        from math import gcd
        factor=gcd(source_rate,16000)
        self.audio=resample_poly(self.audio,16000//factor,source_rate//factor).astype(np.float32)
        self.window.mode='toggle'
        self.hotkey_press(); self.hotkey_release(); self.pump_until(lambda:self.window.recording)
        self.hotkey_press(); self.hotkey_release(); self.pump_until(lambda:bool(self.injected),timeout=30)
        self.assertIn('country',self.qapp.clipboard().text().lower())

    def tearDown(self):
        self.window.listener.stop(); self.window.tray.hide(); self.window.close()
        self.init_patch.stop()
        for patch in reversed(self.patches): patch.stop()
        self.qapp.processEvents()
