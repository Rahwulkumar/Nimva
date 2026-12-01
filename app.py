import os, sys, threading, math
from pathlib import Path
import numpy as np
import sounddevice as sd
import sherpa_onnx
import windows_input
from pynput import keyboard
from PySide6.QtCore import Qt, Signal, QObject, QTimer, QSettings, QRectF, QSignalBlocker
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QHBoxLayout, QVBoxLayout, QPushButton, QComboBox, QFrame, QSizePolicy, QSystemTrayIcon, QMenu
from PySide6.QtGui import QActionGroup, QIcon, QPainter, QColor, QPen, QPixmap

ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'TenerifeWindows'
MODEL = ROOT / 'sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8'
RATE = 16000

class ClickFrame(QFrame):
    clicked = Signal()
    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton: event.accept()
        else: super().mousePressEvent(event)
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

class Waveform(QWidget):
    """A decorative mark; it does not represent microphone volume."""
    def __init__(self):
        super().__init__(); self.setFixedSize(27, 24)
    def paintEvent(self, event):
        painter=QPainter(self); painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen); painter.setBrush(QColor('#eee5d8'))
        for x,h in [(1,5),(6,12),(11,19),(16,12),(21,5)]:
            painter.drawRoundedRect(QRectF(x, (24-h)/2, 3, h), 1.5, 1.5)

class StateMark(QWidget):
    def __init__(self):
        super().__init__(); self.setFixedSize(16,16); self.state='ready'; self.angle=0
        self.timer=QTimer(self); self.timer.timeout.connect(self.tick)
    def tick(self):
        self.angle=(self.angle+30)%360; self.update()
    def set_state(self,state):
        self.state=state
        if state=='transcribing': self.timer.start(80)
        else: self.timer.stop()
        self.setVisible(state in ('listening','transcribing')); self.update()
    def paintEvent(self,event):
        painter=QPainter(self); painter.setRenderHint(QPainter.Antialiasing)
        if self.state=='listening':
            painter.setPen(Qt.NoPen); painter.setBrush(QColor('#ef8175')); painter.drawEllipse(QRectF(4,4,8,8))
        elif self.state=='transcribing':
            painter.setBrush(Qt.NoBrush); painter.setPen(QPen(QColor('#e8e1d8'),2,Qt.SolidLine,Qt.RoundCap))
            painter.drawArc(QRectF(3,3,10,10),self.angle*16,240*16)

class CompanionWidget(QWidget):
    """The listening pose reacts to the level of the current recording."""
    CHOICES=('capybara', 'cat', 'corgi', 'none')
    def __init__(self, parent, choice='capybara'):
        super().__init__(parent); self.setFixedSize(70,74)
        self.sheet=QPixmap(str(Path(__file__).resolve().parent / 'assets' / 'companions.png'))
        frame_width=self.sheet.width()//4
        self.sprites=[self.sheet.copy(frame_width*index,0,frame_width,self.sheet.height()) for index in range(4)] if frame_width else []
        others=QPixmap(str(Path(__file__).resolve().parent / 'assets' / 'other_companions.png'))
        cell_width=others.width()//4; cell_height=others.height()//2
        self.animals={'capybara':self.sprites}
        for row,name in enumerate(('cat','corgi')):
            self.animals[name]=[others.copy(cell_width*i,cell_height*row,cell_width,cell_height) for i in range(4)] if cell_width and cell_height else []
        self.choice='none'; self.state='ready'; self.phase=0
        self.level=0.0
        self.timer=QTimer(self); self.timer.setInterval(80); self.timer.timeout.connect(self.tick)
        self.set_choice(choice)
    def tick(self):
        self.phase += 1; self.update()
    def set_choice(self,choice):
        self.choice=choice if choice in self.CHOICES else 'capybara'
        visible=self.choice!='none' and bool(self.animals.get(self.choice))
        self.setVisible(visible)
        if visible: self.timer.start()
        else: self.timer.stop()
        self.update()
    def set_state(self,state):
        state=state if state in ('ready','listening','transcribing','error') else 'ready'
        if state!=self.state: self.state=state; self.phase=0
        if state!='listening': self.level=0.0
        self.update()
    def set_level(self,level):
        if self.state=='listening': self.level=max(0.0,min(1.0,float(level)*8.0)); self.update()
    def animation_frame(self):
        if self.state=='listening': return 2 if self.choice!='capybara' and self.level>0.2 else 1
        if self.state=='error': return 1
        sequences={'ready':(0,0,3,0), 'transcribing':(3,3,0,3)}
        ticks={'ready':24, 'transcribing':17}
        return sequences[self.state][(self.phase//ticks[self.state])%4]
    def paintEvent(self,event):
        if self.choice=='none' or not self.animals.get(self.choice): return
        painter=QPainter(self); painter.setRenderHint(QPainter.Antialiasing); painter.setRenderHint(QPainter.SmoothPixmapTransform)
        t=self.phase*0.08
        if self.state=='listening': bob=(0.7+2.2*self.level)*abs(math.sin(t*4.2)); tilt=(1.0+3.0*self.level)*math.sin(t*4.2)
        elif self.state=='transcribing': bob=0.8*math.sin(t*2); tilt=4.0*math.sin(t*2)
        elif self.state=='error': bob=0; tilt=3.0*math.sin(t*3)
        else: bob=0.8*math.sin(t*1.6); tilt=0.8*math.sin(t*1.6)
        sprite=self.animals[self.choice][self.animation_frame()]
        painter.translate(35,70-bob); painter.rotate(tilt)
        width=min(68.0,68.0*sprite.width()/sprite.height())
        painter.drawPixmap(QRectF(-width/2,-68,width,68),sprite,QRectF(sprite.rect()))
        painter.resetTransform()
        if self.state=='transcribing':
            painter.setPen(Qt.NoPen); painter.setBrush(QColor('#e8e1d8'))
            for x,y,size in [(57,16,3),(62,11,4),(65,5,5)]: painter.drawEllipse(QRectF(x,y,size,size))

class Events(QObject):
    status = Signal(str)
    paste = Signal(str, object)
    error = Signal(str)
    start = Signal()
    stop = Signal()
    level = Signal(float)

class App(QWidget):
    def __init__(self):
        super().__init__()
        self.events=Events(); self.events.status.connect(self.show_status); self.events.paste.connect(self.paste_text)
        self.events.error.connect(self.show_error); self.events.start.connect(self.hotkey_pressed); self.events.stop.connect(self.hotkey_released)
        self.events.level.connect(self.companion_level)
        self.lock=threading.Lock(); self.pressed=False; self.recording=False; self.busy=True; self.frames=[]; self.model=None
        self.compact=False; self.controls_open=False
        self.compact_timer=QTimer(self); self.compact_timer.setSingleShot(True); self.compact_timer.timeout.connect(self.compact_indicator)
        self.settings=QSettings('Nimva', 'Voice')
        self.ready_announced=False
        self.mode=self.settings.value('mode', 'toggle')
        if self.mode not in ('toggle', 'hold'): self.mode='toggle'
        self.setWindowTitle('Nimva')
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_TranslucentBackground)
        self.pill=ClickFrame(self); self.pill.setObjectName('dictationPill'); self.pill.clicked.connect(self.toggle_controls); self.pill.setToolTip('Click to open controls')
        self.pill.setStyleSheet("""QFrame#dictationPill { background:#171717; border:1px solid #333333; border-top:0; border-top-left-radius:0px; border-top-right-radius:0px; border-bottom-left-radius:18px; border-bottom-right-radius:18px; }""")
        self.waveform=Waveform()
        self.label=QLabel('Starting…'); self.label.setMinimumWidth(0); self.label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred); self.label.setStyleSheet('color:#f2eade;background:transparent;border:none;font: 600 13px Segoe UI;')
        self.key_hint=QLabel('F8'); self.key_hint.setAlignment(Qt.AlignCenter)
        self.key_hint.setFixedSize(28,24); self.key_hint.setStyleSheet('background:#353535;color:#f2eade;border:0;border-radius:7px;font: 600 11px Segoe UI;')
        self.state_mark=StateMark(); self.state_mark.set_state('ready')
        self.chevron=QLabel('⌄'); self.chevron.setAlignment(Qt.AlignCenter); self.chevron.setFixedWidth(12); self.chevron.setStyleSheet('color:#b8afa3;background:transparent;border:none;font: 600 14px Segoe UI;'); self.chevron.hide()
        self.pill.setFixedSize(224,42)
        self.companion=CompanionWidget(self,self.settings.value('companion','capybara'))
        outer=QHBoxLayout(self); outer.setContentsMargins(0,0,0,0); outer.setSpacing(2)
        outer.addWidget(self.companion,0,Qt.AlignTop)
        self.column=QVBoxLayout(); self.column.setContentsMargins(0,0,0,0); self.column.setSpacing(3)
        outer.addLayout(self.column); self.column.addWidget(self.pill,0,Qt.AlignTop)
        self.pill_layout=QHBoxLayout(self.pill); self.pill_layout.setContentsMargins(15,0,14,0); self.pill_layout.setSpacing(10)
        self.pill_layout.addWidget(self.waveform); self.pill_layout.addWidget(self.label,1); self.pill_layout.addWidget(self.key_hint); self.pill_layout.addWidget(self.state_mark); self.pill_layout.addWidget(self.chevron)
        for child in (self.waveform,self.label,self.key_hint,self.state_mark,self.chevron): child.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.drawer=QFrame(self); self.drawer.setObjectName('controls'); self.drawer.setFixedSize(224,112)
        self.drawer.setStyleSheet('''QFrame#controls { background:#1c1c1c; border:1px solid #393939; border-radius:14px; } QPushButton, QComboBox { background:#292929; color:#f2eade; border:0; border-radius:8px; padding:0 12px; font: 600 12px Segoe UI; } QPushButton { text-align:left; } QPushButton:hover, QComboBox:hover { background:#3a3a3a; } QPushButton:disabled, QComboBox:disabled { color:#777777; } QComboBox QAbstractItemView { background:#292929; color:#f2eade; selection-background-color:#494949; }''')
        controls=QVBoxLayout(self.drawer); controls.setContentsMargins(8,7,8,7); controls.setSpacing(4)
        self.speak_button=QPushButton(); self.mode_combo=QComboBox(); self.animal_combo=QComboBox()
        self.mode_combo.addItem('F8: Press to start / stop','toggle'); self.mode_combo.addItem('F8: Hold to speak','hold')
        for choice,label in [('capybara','Capybara'),('cat','Cat'),('corgi','Corgi'),('none','No animal')]: self.animal_combo.addItem('Animal: '+label,choice)
        for button in (self.speak_button,self.mode_combo,self.animal_combo):
            button.setFixedHeight(29); button.setFocusPolicy(Qt.NoFocus); controls.addWidget(button)
        self.speak_button.clicked.connect(self.speak_from_notch); self.mode_combo.currentIndexChanged.connect(self.select_mode); self.animal_combo.currentIndexChanged.connect(self.select_companion)
        self.column.addWidget(self.drawer,0,Qt.AlignTop); self.drawer.hide(); self.refresh_controls()
        width,height=(224,42) if self.companion.choice=='none' else (296,74)
        self.setFixedSize(width,height); area=QApplication.primaryScreen().availableGeometry(); self.move(area.center().x()-width//2,area.top())
        self.tray=QSystemTrayIcon(QIcon(str(Path(__file__).resolve().parent / 'nimva.ico')),self)
        self.tray.setToolTip('Nimva — F8 voice dictation')
        menu=QMenu()
        menu.setStyleSheet('''QMenu { background:#171d2c; color:#f1f4ff; border:1px solid #39445e; border-radius:10px; padding:6px; font: 13px Segoe UI; } QMenu::item { padding:8px 22px 8px 28px; border-radius:6px; } QMenu::item:selected { background:#303d60; } QMenu::item:disabled { color:#93a1be; } QMenu::separator { height:1px; background:#39445e; margin:5px 8px; } QMenu::indicator { width:14px; height:14px; }''')
        title=menu.addAction('Nimva · Voice dictation'); title.setEnabled(False)
        menu.addSeparator()
        self.mode_group=QActionGroup(self); self.mode_group.setExclusive(True)
        self.mode_actions={}
        for mode,label in [('toggle','Press F8 to start / stop'),('hold','Hold F8 to speak')]:
            action=menu.addAction(label); action.setCheckable(True); action.setData(mode)
            action.setChecked(mode==self.mode); self.mode_group.addAction(action); self.mode_actions[mode]=action
        self.mode_group.triggered.connect(self.change_mode)
        petmenu=menu.addMenu('Companion'); self.companion_group=QActionGroup(self); self.companion_group.setExclusive(True)
        for choice,label in [('capybara','Capybara'),('cat','Cat'),('corgi','Corgi'),('none','None')]:
            action=petmenu.addAction(label); action.setCheckable(True); action.setData(choice)
            action.setChecked(choice==self.companion.choice); self.companion_group.addAction(action)
        self.companion_group.triggered.connect(self.change_companion)
        menu.addSeparator(); menu.addAction('Show indicator',self.show_indicator); menu.addAction('Quit',self.quit_app)
        self.tray.setContextMenu(menu); self.tray.show()
        self.listener=keyboard.Listener(on_press=self.on_press,on_release=self.on_release); self.listener.start()
        threading.Thread(target=self.load_model,daemon=True).start()
    def load_model(self):
        try:
            files=[MODEL/'encoder.int8.onnx',MODEL/'decoder.int8.onnx',MODEL/'joiner.int8.onnx',MODEL/'tokens.txt']
            if not all(p.is_file() for p in files): raise RuntimeError('Speech model not found. Run Download-Model.bat and restart the app.')
            self.model=sherpa_onnx.OfflineRecognizer.from_transducer(encoder=str(files[0]),decoder=str(files[1]),joiner=str(files[2]),tokens=str(files[3]),num_threads=max(1,min(4,os.cpu_count() or 2)),sample_rate=RATE,feature_dim=80,model_type='nemo_transducer',provider='cpu')
            self.busy=False; self.events.status.emit(self.ready_text())
        except Exception as e: self.events.status.emit('●   Setup needed'); self.events.error.emit(str(e))
    def on_press(self,key):
        if key != keyboard.Key.f8: return
        with self.lock:
            if self.pressed: return
            self.pressed=True
        self.events.start.emit()
    def on_release(self,key):
        if key != keyboard.Key.f8: return
        with self.lock:
            if not self.pressed: return
            self.pressed=False
        self.events.stop.emit()
    def ready_text(self):
        return 'F8  ·  Press to speak' if self.mode=='toggle' else 'F8  ·  Hold to speak'
    def hotkey_pressed(self):
        if self.mode == 'toggle' and self.recording:
            self.finish()
        else:
            self.begin()
    def hotkey_released(self):
        if self.mode == 'hold':
            self.finish()
    def change_mode(self, action):
        if self.recording or self.busy:
            self.mode_actions[self.mode].setChecked(True)
            self.show_error('Finish the current recording before changing modes.')
            return
        self.mode=action.data()
        self.mode_actions[self.mode].setChecked(True)
        self.settings.setValue('mode',self.mode)
        self.refresh_controls()
        self.show_status(self.ready_text())
    def change_companion(self,action):
        self.companion.set_choice(action.data())
        action.setChecked(True)
        self.resize_indicator()
        self.settings.setValue('companion',self.companion.choice)
        self.refresh_controls()
    def refresh_controls(self):
        self.speak_button.setText('Stop recording' if self.recording else 'Start speaking')
        self.speak_button.setEnabled(self.recording or not self.busy)
        self.mode_combo.setEnabled(not self.recording and not self.busy)
        with QSignalBlocker(self.mode_combo): self.mode_combo.setCurrentIndex(self.mode_combo.findData(self.mode))
        with QSignalBlocker(self.animal_combo): self.animal_combo.setCurrentIndex(self.animal_combo.findData(self.companion.choice))
    def toggle_controls(self):
        self.controls_open=not self.controls_open
        self.compact_timer.stop(); self.compact=not self.controls_open
        self.drawer.setVisible(self.controls_open)
        self.refresh_controls(); self.resize_indicator(); self.show()
    def speak_from_notch(self):
        if self.controls_open: self.toggle_controls()
        if self.recording: self.finish()
        elif not self.busy: self.begin()
    def select_mode(self,index):
        choice=self.mode_combo.itemData(index)
        if choice in self.mode_actions: self.change_mode(self.mode_actions[choice])
    def select_companion(self,index):
        choice=self.animal_combo.itemData(index)
        if choice not in self.companion.CHOICES: return
        action=next(a for a in self.companion_group.actions() if a.data()==choice)
        self.change_companion(action)
    def resize_indicator(self):
        center=self.x()+self.width()//2
        self.label.setVisible(not self.compact)
        self.key_hint.setVisible(not self.compact and self.companion.state=='ready')
        self.chevron.setVisible(self.compact and self.companion.state not in ('listening','transcribing'))
        self.pill.setFixedSize(*( (72,32) if self.compact else (224,42) ))
        self.pill_layout.setContentsMargins(*( (8,0,8,0) if self.compact else (15,0,14,0) ))
        self.pill_layout.setSpacing(5 if self.compact else 10)
        if self.compact: width,height=(72,32) if self.companion.choice=='none' else (144,74)
        elif self.companion.choice=='none': width,height=224,42
        else: width,height=296,74
        if self.controls_open: height=157
        self.setFixedSize(width,height); self.move(center-width//2,self.y())
    def compact_indicator(self):
        if self.controls_open or self.companion.state not in ('ready','listening'): return
        self.compact=True; self.resize_indicator()
    def companion_level(self,level):
        if self.recording: self.companion.set_level(level)
    def show_indicator(self):
        if not self.controls_open: self.toggle_controls()
        self.show()
    def compact_when_idle(self):
        if not self.recording and self.companion.state!='transcribing' and not self.controls_open:
            self.compact=True; self.resize_indicator()
    
    def begin(self):
        if self.busy or self.recording: return
        stream = None
        try:
            self.frames = []
            self.audio_overflow = False
            level_counter = [0]
            # Many Windows devices accept only their native rate, commonly 48 kHz.
            # Prefer 16 kHz, but use and resample the device rate when necessary.
            try:
                sd.check_input_settings(samplerate=RATE, channels=1, dtype='float32')
                self.capture_rate = RATE
            except (sd.PortAudioError, ValueError):
                self.capture_rate = int(round(sd.query_devices(kind='input')['default_samplerate']))
                sd.check_input_settings(samplerate=self.capture_rate, channels=1, dtype='float32')
            def callback(indata, _frame_count, _timing, status):
                if status.input_overflow:
                    self.audio_overflow = True
                self.frames.append(indata.copy())
                level_counter[0]+=1
                if level_counter[0]%4==0 and indata.size:
                    level_signal=getattr(self.events,'level',None)
                    if level_signal is not None: level_signal.emit(float(np.sqrt(np.mean(indata*indata))))
            stream=sd.InputStream(samplerate=self.capture_rate,channels=1,dtype='float32',callback=callback)
            stream.start()
            self.stream = stream
            self.capture_target = windows_input.foreground_window()
            self.recording=True; self.events.status.emit('●  Listening · F8 to stop' if self.mode=='toggle' else '●  Listening · release F8')
        except Exception as e:
            if stream is not None:
                try: stream.close()
                except Exception: pass
            self.events.status.emit('●   Microphone unavailable')
            self.events.error.emit('Microphone error: '+str(e))
    def finish(self):
        if not self.recording: return
        self.recording=False; self.busy=True
        try:
            self.stream.stop()
        except Exception as e:
            self.busy=False; self.events.status.emit('●   Recording failed'); self.events.error.emit('Microphone error: '+str(e)); return
        finally:
            try: self.stream.close()
            except Exception: pass
        frames=self.frames; self.frames=[]; self.events.status.emit('Transcribing…')
        threading.Thread(target=self.transcribe,args=(frames,self.capture_rate,self.audio_overflow,self.capture_target),daemon=True).start()
    def transcribe(self,frames,capture_rate=RATE,overflow=False,target=None):
        queued = False
        try:
            if not frames: raise RuntimeError('No microphone audio was captured.')
            audio=np.concatenate(frames).reshape(-1)
            if len(audio)<capture_rate//5: self.events.status.emit('●   Recording too short'); return
            if overflow: raise RuntimeError('Audio input overflowed; please try again.')
            if capture_rate != RATE:
                from math import gcd
                from scipy.signal import resample_poly
                divisor = gcd(capture_rate, RATE)
                audio = resample_poly(audio, RATE // divisor, capture_rate // divisor).astype(np.float32, copy=False)
            stream=self.model.create_stream(); stream.accept_waveform(RATE,audio); self.model.decode_stream(stream)
            result=stream.result.text.strip()
            if result:
                queued = True
                self.events.paste.emit(result,target)
            else: self.events.status.emit('●   No speech detected')
        except Exception as e:
            self.events.status.emit('●   Transcription failed')
            self.events.error.emit('Transcription error: '+str(e))
        finally:
            if not queued: self.busy=False
    def paste_text(self,text,target):
        try:
            QApplication.clipboard().setText(text)
            sent, reason = windows_input.send_paste(target)
            if sent:
                self.events.status.emit('✓   Paste sent')
            else:
                self.events.status.emit('●   Text copied')
                self.events.error.emit(reason)
        except Exception as e: self.events.status.emit('●   Paste failed'); self.events.error.emit('Clipboard or paste error: '+str(e))
        finally: self.busy=False
        QTimer.singleShot(1800,self.reset_status)
    def reset_status(self):
        if not self.busy and not self.recording:
            self.show_status(self.ready_text())
    def show_status(self,s):
        if s == self.ready_text(): text,state='Ready','ready'
        elif 'Listening' in s: text,state='Listening','listening'
        elif 'Transcribing' in s: text,state='Transcribing','transcribing'
        elif 'No speech detected' in s: text,state='Oops! No speech','error'
        elif 'Recording too short' in s: text,state='Oops! Too short','error'
        elif any(reason in s for reason in ('failed','unavailable','Setup needed')): text,state='Oops! Try again','error'
        else: text,state=s.strip(' ●✓'), 'other'
        self.label.setText(text)
        self.label.setToolTip(s)
        self.key_hint.setVisible(state=='ready')
        self.state_mark.set_state(state)
        self.companion.set_state(state)
        self.refresh_controls()
        self.compact_timer.stop()
        if state=='listening' and self.controls_open:
            self.controls_open=False; self.drawer.hide(); self.resize_indicator()
        if self.compact: self.compact=False; self.resize_indicator()
        if state in ('ready','listening') and not self.controls_open: self.compact_timer.start(1500)
        if state in ('listening','transcribing'): self.show()
        elif state=='ready':
            self.show()
            if not self.ready_announced:
                self.ready_announced=True
                self.tray.showMessage('Nimva','Ready. Press F8 to start dictating.',QSystemTrayIcon.Information,3000)
        else:
            self.show()
            QTimer.singleShot(3000 if state=='error' else 1800,self.compact_when_idle)
    def show_error(self,s):
        self.tray.showMessage('Nimva',s,QSystemTrayIcon.Warning,10000)
        if sys.stderr is not None:
            print(s, file=sys.stderr)
    def quit_app(self):
        self.listener.stop()
        if self.recording:
            self.stream.stop(); self.stream.close()
        self.tray.hide(); QApplication.quit()

if __name__=='__main__':
    app=QApplication(sys.argv); app.setQuitOnLastWindowClosed(False)
    window=App(); window.show(); sys.exit(app.exec())
