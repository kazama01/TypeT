from pathlib import Path
import audio_duck
from types import SimpleNamespace
class Level:
    def __init__(self,v):self.v=v
    def GetMasterVolume(self):return self.v
    def GetMute(self):return False
    def SetMasterVolume(self,level,ctx):self.v=level
def session(pid):
    return SimpleNamespace(ProcessId=pid,InstanceIdentifier=str(pid),State=1,SimpleAudioVolume=Level(.8))
me,other,late=map(session,range(3))
m=audio_duck.Mixer(0)
m.lower([me,other],30)
assert me.SimpleAudioVolume.v==.8 and other.SimpleAudioVolume.v==.24
m.lower([other,late],30)
assert other.SimpleAudioVolume.v==late.SimpleAudioVolume.v==.24
late.SimpleAudioVolume.v=.6
m.restore()
assert other.SimpleAudioVolume.v==.8 and late.SimpleAudioVolume.v==.6
m.lower([other],0);assert other.SimpleAudioVolume.v==0
m.restore();assert other.SimpleAudioVolume.v==.8
second=audio_duck.Mixer(99)
m.lower([other],50);second.lower([other],50)
assert other.SimpleAudioVolume.v==.4 and not second.saved
m.restore()
second.lower([other],50)
assert other.SimpleAudioVolume.v==.4
second.restore()
assert other.SimpleAudioVolume.v==.8
helper=audio_duck.Ducking()
helper.warm();proc=helper.proc
helper.close();assert proc.wait(timeout=8)==0
print('Helper started and exited normally')
exec(Path('check_preferences.py').read_text(encoding='utf8').split('try:\n    w=preferences')[0])
try:
    w=preferences()
    tabs=next(c for c in widgets(w) if isinstance(c,ms.ttk.Notebook))
    tabs.select(3);pump()
    scale=next(c for c in widgets(w) if isinstance(c,tk.Scale))
    assert scale.get()==30
    scale.set(45);click(w,'Save')
    assert ms.load().background_volume==45
    sd.play=lambda *args:None
    audio=Path('47-0.wav').read_bytes()
    play();assert duck.start.call_args.args[0]==45
    stop();assert duck.mock_calls[-1][0]=='stop'
    play();pump(3.1);assert speech is None and duck.mock_calls[-1][0]=='stop'
    sd.play=Mock(side_effect=OSError())
    play();assert duck.mock_calls[-1][0]=='stop'
finally:close()
duck.close.assert_called_once()
print('PASS: settings, skip self, level changes, late sessions, replay, stop, failure, close')
