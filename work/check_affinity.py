from pathlib import Path
exec(Path('check_preferences.py').read_text(encoding='utf8').split('def widgets')[0])
from ctypes import wintypes as wt
user=ctypes.windll.user32
user.GetAncestor.restype=wt.HWND
def flag(win):
    value=wt.DWORD()
    hwnd=user.GetAncestor(ctypes.c_void_p(win.winfo_id()),2)
    assert user.GetWindowDisplayAffinity(ctypes.c_void_p(hwnd),ctypes.byref(value))
    return value.value
def flags():
    pump(.18)
    return tuple(flag(w) for w in (app,pet.pet,pet.chat))
ImageGrab.grab=lambda **kw:Image.new('RGB',(480,320),'gray')
vision_mode.set('Text only')
try:
    assert flags()==(0,0,0)
    pet.settings();pump()
    toggle_live();assert flag(app)==17
    pet.show()
    print('During',flags(),flush=True)
    assert flags()[1:]==(17,17)
    pet.escape(None)
    print('Stopped via Escape',flags(),flush=True)
    assert flags()==(0,0,0)
    pet.settings();toggle_live();pet.show();assert flags()[1:]==(17,17)
    pet.hide_chat();pump();end_live()
    print('Stopped with chat hidden',flags(),flush=True)
    assert flags()==(0,0,0)
    pet.show_chat();assert flags()==(0,0,0)
    pet.settings();toggle_live();pet.show();assert flags()[1:]==(17,17)
    pet.settings();toggle_live();assert flags()==(0,0,0)
    pet.show();assert flags()==(0,0,0)
    pet.settings();toggle_live();pet.show();assert flags()[1:]==(17,17)
    received((live,None,0));assert flags()==(0,0,0)
    print('PASS: Escape, hidden chat, mode switching, capture error, repeated sessions')
finally:close()
