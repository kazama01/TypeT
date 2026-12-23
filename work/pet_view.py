"""Small floating view over the same Type T conversation and speech controls."""
import ctypes, json, os, tkinter as tk
from pathlib import Path
from PIL import Image,ImageTk
from ctypes import wintypes
from action_ui import pause_capture
KEY='#02fe01'
PAPER='#fffaf5'
INK='#392d2c'
ROSE='#974831'
MUTED='#85645a'
class Pet:
    def __init__(self,g):
        self.g=g
        self.root=g['app']
        self.active=False
        self.opened=True
        self.press=(0,0,0,0)
        self.dragging=False
        self.last=None
        self.pref=Path(os.environ['LOCALAPPDATA'])/'TypeT'/'pet.json'
        self.entryvar=tk.StringVar()
        g['field'].config(textvariable=self.entryvar)
        self.pet=self.window('Type T • Expressive')
        self.chat=self.window('Type T • Expressive chat')
        self.image=Image.open('pet.png')
        self.factor=max(1,min(1.45,self.root.winfo_fpixels('1i')/105))
        self.w=int(338*self.factor)
        self.size=int(186*self.factor)
        self.area()
        self.x=self.right-205;self.y=self.bottom-self.size-30
        try:
            prefs=json.loads(self.pref.read_text())
            self.x=int(prefs['x']);self.y=int(prefs['y']);self.size=int(prefs['size'])
        except (ValueError,OSError,KeyError,TypeError):pass
        # Keep the previous chat reachable during an upgrade.
        old=ctypes.windll.user32.FindWindowW(None,'Type T • Companion')
        rect=wintypes.RECT()
        if old and ctypes.windll.user32.IsWindowVisible(old) and ctypes.windll.user32.GetWindowRect(old,ctypes.byref(rect)):
            if abs(rect.top-self.y)<self.size+70:
                self.y=max(self.top,rect.top-self.size-90)
        self.avatar=tk.Label(self.pet,bg=KEY,bd=0,cursor='hand2',highlightthickness=0)
        self.avatar.pack()
        self.badge=tk.Label(self.pet,text='● LIVE',font=('Segoe UI',9,'bold'),fg='white',bg='#ab3341',cursor='hand2')
        self.badge.bind('<Button-1>',lambda e:self.g['end_live']())
        from companion_motion import Animator
        self.motion=Animator(self)
        self.resize(self.size,False)
        self.paper=tk.Canvas(self.chat,bd=0,bg=KEY,highlightthickness=0,width=self.w,height=200)
        self.paper.pack()
        self.body=tk.Frame(self.paper,bg=PAPER)
        self.paper.create_window(21,12,window=self.body,width=self.w-42,anchor='nw',tags='body')
        head=self.row()
        self.name=self.label(head,'Type T',11,ROSE,'bold')
        self.name.pack(side='left')
        self.btn(head,'—',self.hide_chat).pack(side='right')
        self.settings_button=self.btn(head,'Settings',g['preferences'])
        self.settings_button.pack(side='right',padx=4)
        self.cancel_button=self.btn(head,'Cancel',g['cancel_pending'],ROSE,'white')
        self.full_button=self.btn(head,'Full',self.settings)
        self.full_button.pack(side='right')
        self.replay=self.btn(head,'Replay',g['play'])
        self.replay.pack(side='right')
        self.en=self.label(self.body,'',11,INK,'bold')
        self.en.pack(anchor='w',fill='x',pady=(5,2))
        self.ja=self.label(self.body,'',9,MUTED)
        self.ja.pack(anchor='w',fill='x')
        self.route=self.label(self.body,'',9,ROSE,'bold')
        self.route.config(textvariable=g['route_info'],cursor='hand2')
        self.route.bind('<Button-1>',g['cancel_astra'])
        self.cost=self.label(self.body,'',9,MUTED)
        self.cost.config(textvariable=g['meter'],cursor='hand2')
        self.cost.bind('<Button-1>',g['costs'])
        self.cost.pack(anchor='w',fill='x',pady=(3,0))
        self.note=self.label(self.body,'',9,ROSE)
        self.note.bind('<Button-1>',g['replace_acronym'])
        self.note.pack(anchor='w',fill='x',pady=(5,7))
        line=self.row()
        self.talk=self.btn(line,'Talk',self.record,'#f0e3dc',ROSE)
        self.talk.pack(side='left',ipady=3)
        self.send=self.btn(line,'Send',self.send_text,ROSE,'white')
        self.send.pack(side='right',ipady=3)
        tray=tk.Frame(line,bg='#ecdfd8',padx=1,pady=1);tray.pack(side='left',fill='both',expand=True,padx=6)
        self.entry=tk.Entry(tray,textvariable=self.entryvar,font=('Segoe UI',11),bg='white',fg=INK,
                            insertbackground=ROSE,bd=0,width=10,highlightthickness=0)
        self.entry.pack(fill='both',expand=True,ipadx=3)
        self.entry.bind('<Button-1>',lambda e:self.focus())
        self.entry.bind('<Return>',self.send_text)
        self.entry.bind('<KP_Enter>',self.send_text)
        self.entry.bind('<Control-Shift-S>',g['save_screen'])
        self.menu=tk.Menu(self.pet,tearoff=False)
        self.menu.add_command(label='Chat',command=self.focus)
        self.menu.add_command(label='Full window',command=self.settings)
        self.menu.add_command(label='Settings',command=g['preferences'])
        self.menu.add_command(label='Save screenshot',command=g['save_screen'])
        self.menu.add_command(label='Stop vision',command=g['end_live'])
        self.menu.add_separator()
        for h in (130,190,260):
            self.menu.add_command(label=f'Size  ·  {h} px',command=lambda h=h:self.resize(h))
        self.menu.add_separator()
        self.animate=tk.BooleanVar(value=True)
        self.menu.add_checkbutton(label='Idle motion',variable=self.animate,command=lambda:setattr(self.motion,'enabled',self.animate.get()))
        self.menu.add_command(label='Quit Type T',command=g['close'])
        for widget in (self.avatar,self.name,head):
            widget.bind('<ButtonPress-1>',self.down)
            widget.bind('<B1-Motion>',self.move)
            widget.bind('<ButtonRelease-1>',self.release)
            widget.bind('<Button-3>',self.popup)
        self.avatar.bind('<Enter>',self.enter)
        self.avatar.bind('<Leave>',self.leave)
        self.chat.bind('<Leave>',self.leave)
        self.chat.bind('<Control-l>',self.focus)
        self.chat.bind('<Control-Return>',self.send_text)
        for window in (self.chat,self.pet):
            window.bind('<Escape>',self.escape)
        self.root.after(100,self.tick)

    def window(self,title):
        win=tk.Toplevel(self.root,bg=KEY)
        win.withdraw();win.title(title);win.overrideredirect(True)
        win.attributes('-topmost',True);win.attributes('-transparentcolor',KEY)
        win.protocol('WM_DELETE_WINDOW',self.g['close'])
        return win
    def area(self):
        rect=wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(48,0,ctypes.byref(rect),0)
        self.left,self.top,self.right,self.bottom=rect.left,rect.top,rect.right,rect.bottom
    def row(self):
        f=tk.Frame(self.body,bg=PAPER);f.pack(fill='x');return f
    def label(self,parent,text,size,color,weight='normal'):
        return tk.Label(parent,text=text,bg=PAPER,fg=color,justify='left',anchor='w',
                        wraplength=self.w-46,bd=0,font=('Segoe UI',size,weight))
    def btn(self,parent,title,command,bg=PAPER,fg=MUTED):
        return tk.Button(parent,text=title,command=command,bd=0,bg=bg,fg=fg,cursor='hand2',
                         activebackground='#f1d6c6',activeforeground=INK,padx=6,pady=2,
                         font=('Segoe UI',9,'bold'),highlightthickness=0)
    def resize(self,height,save=True):
        self.size=max(110,min(320,height))
        self.pw=round(self.image.width*self.size/self.image.height)
        self.motion.configure()
        self.position()
        if save:self.save()
    def save(self):
        try:
            self.pref.parent.mkdir(exist_ok=True,parents=True)
            self.pref.write_text(json.dumps(dict(x=self.x,y=self.y,size=self.size)))
        except OSError:pass
    def position(self):
        self.x=max(self.left,min(self.right-self.pw,self.x))
        self.y=max(self.top,min(self.bottom-self.size,self.y))
        self.pet.geometry(f'{self.pw}x{self.size}+{self.x}+{self.y}')
        if not hasattr(self,'body'):return
        self.body.update_idletasks()
        h=self.body.winfo_reqheight()+26
        w=self.w
        onleft=self.x>=w-2
        x=self.x-w+10 if onleft else self.x+self.pw-10
        y=max(self.top,min(self.y+int(.4*self.size)-h//2,self.bottom-h))
        self.chat.geometry(f'{w}x{h}+{x}+{y}')
        self.paper.config(height=h)
        self.paper.delete('edge')
        l,r,t,b=8,w-8,1,h-1
        self.paper.create_polygon(l+18,t,r-18,t,r,t,r,t+18,r,b-18,r,b,r-18,b,l+18,b,l,b,l,b-18,l,t+18,l,t,
                                  smooth=True,splinesteps=16,fill=PAPER,outline='#d5b6a6',width=1,tags='edge')
        a=max(25,min(h-25,self.y+int(.39*self.size)-y))
        edge=r if onleft else l
        self.paper.create_polygon(edge,a-8,w if onleft else 0,a,edge,a+8,fill=PAPER,tags='edge')
        self.paper.tag_lower('edge')
    def protect(self):
        active=self.g['live'] is not None
        protected=True
        for win in (self.pet,self.chat):
            # Hidden windows may retain their capture exclusion when reopened.
            if active and not win.winfo_ismapped():continue
            if not self.g['affinity'](0x11 if active else 0,win):
                protected=False
                if active:
                    self.g['end_live']('Stopped vision to keep the chat out of view.')
                    break
        return protected
    def show(self):
        if self.g['capturing']():return
        if self.g['shot'] is not None:
            self.g['status'].config(text='Send or remove the preview before switching to pet mode.');return
        with pause_capture(self.g):
            self.active=True;self.root.withdraw();self.area()
            self.pet.deiconify();self.pet.lift();self.opened=True;self.last=None
            self.refresh();self.show_chat()
    def settings(self):
        if self.g['capturing']():return
        with pause_capture(self.g):
            self.active=False;self.chat.withdraw();self.pet.withdraw()
            self.root.deiconify();self.root.lift();self.root.focus_force()
            if self.g['live'] and not self.g['affinity'](17):self.g['end_live']()
    def show_chat(self):
        if not self.active or self.g['capturing']():return
        with pause_capture(self.g):
            self.position();self.chat.deiconify();self.chat.lift()
            self.chat.update_idletasks();self.protect()
    def focus(self,event=None):
        if self.g['capturing']():return 'break'
        self.opened=True;self.show_chat();self.entry.focus_force();self.entry.icursor('end')
        return 'break'
    def hide_chat(self):
        if self.g['stream'] is not None:return
        self.opened=False;self.chat.withdraw()
    def escape(self,event):
        if self.g['cancel_pending']():return 'break'
        if self.g['live']:self.g['end_live']()
        else:self.hide_chat()
        return 'break'
    def down(self,e):
        self.dragging=False;self.press=(e.x_root,e.y_root,self.x,self.y)
    def move(self,e):
        a,b,x,y=self.press
        if abs(e.x_root-a)+abs(e.y_root-b)>4:self.dragging=True
        if self.dragging:
            self.x=x+e.x_root-a;self.y=y+e.y_root-b;self.position()
    def release(self,e):
        if self.dragging:self.save()
        elif e.widget is self.avatar and self.opened:self.hide_chat()
        else:self.focus()
        self.dragging=False
    def popup(self,e):
        if self.g['capturing']():return
        self.menu.tk_popup(e.x_root,e.y_root)
    def enter(self,e):
        self.motion.greet()
        if not self.opened and not self.dragging:self.show_chat()
    def leave(self,e):
        self.root.after(450,self.maybe_hide)
    def maybe_hide(self):
        if not self.active or self.opened or self.dragging:return
        x,y=self.pet.winfo_pointerxy()
        for win in (self.pet,self.chat):
            if win.winfo_rootx()-5<=x<=win.winfo_rootx()+win.winfo_width()+5 and win.winfo_rooty()-5<=y<=win.winfo_rooty()+win.winfo_height()+5:return
        self.chat.withdraw()
    def send_text(self,event=None):
        if not self.g['busy'] and self.entryvar.get().strip():
            self.opened=True;self.g['submit']();self.refresh()
        return 'break'
    def record(self):
        self.opened=True;self.g['record']();self.refresh()
    def refresh(self):
        g=self.g
        show,hide=(self.cancel_button,self.settings_button) if g['foreground_cancel'] is not None else (self.settings_button,self.cancel_button)
        if not show.winfo_manager():
            hide.pack_forget()
            show.pack(side='right',padx=4,before=self.full_button)
        state=tuple(g[k]['text'] for k in ('en','ja','status','mic','replay'))+(g['busy'],g['live'] is not None,g['audio'] is not None,g['route_info'].get(),g.get('stopping') is not None)
        if state==self.last:return
        was=self.last;self.last=state
        en,ja,msg,mic,play,busy,live,has_audio,route,stopping=state
        if route:self.route.pack(before=self.cost,anchor='w',fill='x')
        else:self.route.pack_forget()
        self.en.config(text=en);self.ja.config(text=ja)
        if msg.startswith(('Ready','Resumed')):
            msg=g['pending_label']+' is working · Keep chatting' if g.get('astra_pending') else g['mic_hint']+'  ·  /web  ·  /astra'
        if live:
            self.badge.place(relx=.5,rely=1,anchor='s')
            if not busy and g['status']['text'].startswith(('Ready','Resumed')):msg='Vision on  ·  Screen text included  ·  Esc to stop'
        else:self.badge.place_forget()
        if stopping and not busy:msg='Stopping local vision…'
        if g.get('last_recognizer') and msg.startswith('Ctrl+'):
            msg=g['last_recognizer']+' · '+msg
        self.note.config(text=msg,cursor='hand2' if msg.startswith('Did you mean VSR') else '')
        self.entry.config(state='disabled' if busy else 'normal')
        self.send.config(state='disabled' if busy else 'normal')
        self.talk.config(text='Finish' if g['stream'] else 'Talk',state=g['mic']['state'])
        self.replay.config(text=play,state=g['replay']['state'])
        self.position()
        if live and (not was or not was[6]):self.protect()
        if was and was[0]!=en and busy:self.opened=True;self.show_chat()
        if was and was[5] and not busy and self.opened and self.chat.winfo_ismapped():
            g['focus_if_active'](self.entry)
    def tick(self):
        if self.active:self.refresh()
        self.root.after(120,self.tick)
