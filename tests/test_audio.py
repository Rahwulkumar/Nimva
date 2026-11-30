import ast, unittest, types
import numpy as np
from pathlib import Path
src=(Path(__file__).resolve().parents[1] / 'app.py').read_text()
tree=ast.parse(src)
c=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='App')
methods=[x for x in c.body if isinstance(x,ast.FunctionDef) and x.name in ('begin','finish','transcribe')]
code=compile(ast.fix_missing_locations(ast.Module(body=[ast.ClassDef(name='Harness',bases=[],keywords=[],body=methods,decorator_list=[])],type_ignores=[])),'app.py','exec')
class Signal:
 def __init__(self): self.items=[]
 def emit(self,*x): self.items.append(x[0] if len(x)==1 else x)
class Stream:
 def __init__(self,**kwargs):self.args=kwargs;self.closed=False
 def start(self):
  if getattr(sd,'fail_start',False): raise RuntimeError('start error')
 def stop(self): pass
 def close(self): self.closed=True
class SD:
 PortAudioError=RuntimeError
 def __init__(self):self.fail_start=False;self.fallback=False;self.last=None
 def check_input_settings(self,**kwargs):
  if self.fallback and kwargs['samplerate']==16000:raise RuntimeError('unsupported')
 def query_devices(self,**kwargs):return {'default_samplerate':48000}
 def InputStream(self,**kwargs):self.last=Stream(**kwargs);return self.last
sd=SD()
class ASR:
 def __init__(self):self.wave=None
 def create_stream(self):
  owner=self
  class X:
   result=types.SimpleNamespace(text='hello world')
   def accept_waveform(self,rate,audio): owner.wave=(rate,audio)
  return X()
 def decode_stream(self,stream):pass
class Thread:
 def __init__(self,target,args,daemon):self.target=target;self.args=args
 def start(self):self.target(*self.args)
ns={'sd':sd,'np':np,'RATE':16000,'windows_input':types.SimpleNamespace(foreground_window=lambda:123),'threading':types.SimpleNamespace(Thread=Thread)}
exec(code,ns)
class Tests(unittest.TestCase):
 def setUp(self):
  sd.fallback=False;sd.fail_start=False
  self.a=ns['Harness']();self.a.mode='toggle';self.a.ready_text=lambda:'ready';self.a.busy=False;self.a.recording=False;self.a.model=ASR();self.a.events=types.SimpleNamespace(status=Signal(),error=Signal(),paste=Signal())
 def test_16k_capture_and_transcription(self):
  self.a.begin(); cb=sd.last.args['callback'];cb(np.ones((8000,1),dtype=np.float32),8000,None,types.SimpleNamespace(input_overflow=False));self.a.finish()
  self.assertEqual(self.a.model.wave[0],16000);self.assertEqual(len(self.a.model.wave[1]),8000);self.assertEqual(self.a.events.paste.items,[('hello world',123)]);self.assertTrue(self.a.busy) # Remains busy until the UI consumes the result.
 def test_fallback_resamples_native_device(self):
  sd.fallback=True;self.a.begin();self.assertEqual(self.a.capture_rate,48000)
  sd.last.args['callback'](np.ones((24000,1),dtype=np.float32),24000,None,types.SimpleNamespace(input_overflow=False));self.a.finish()
  self.assertEqual(len(self.a.model.wave[1]),8000);self.assertEqual(self.a.events.paste.items,[('hello world',123)])
 def test_overflow_blocks_bad_transcription(self):
  self.a.begin();sd.last.args['callback'](np.ones((8000,1),dtype=np.float32),8000,None,types.SimpleNamespace(input_overflow=True));self.a.finish()
  self.assertIn('overflowed',self.a.events.error.items[0]);self.assertIsNone(self.a.model.wave)
 def test_failed_start_closes_stream(self):
  sd.fail_start=True;self.a.begin();self.assertTrue(sd.last.closed);self.assertFalse(self.a.recording)
 def test_empty_frames_error_resets_busy(self):
  self.a.busy=True;self.a.transcribe([],16000);self.assertIn('No microphone audio',self.a.events.error.items[0]);self.assertFalse(self.a.busy)
 def test_short_recording_not_transcribed(self):
  self.a.busy=True;self.a.transcribe([np.ones((20,1),dtype=np.float32)],16000);self.assertIsNone(self.a.model.wave);self.assertFalse(self.a.busy)
if __name__ == '__main__':
 unittest.main(verbosity=2)
