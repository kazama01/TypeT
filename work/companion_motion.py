"""Layered sprite renderer for Type T. All coordinates are in the original art space."""
from PIL import Image, ImageTk, ImageDraw, ImageChops, ImageFilter
import math,random,time
from math import sin,pi
clock=time.perf_counter

class Animator:
    def __init__(self,pet):
        self.pet=pet
        self.start=clock()
        self.next_blink=self.start+2.2
        self.next_gesture=self.start+random.uniform(10,18)
        self.gesture=self.start
        self.greeting=self.start
        self.speaking=0.
        self.listening=0.
        self.last=None
        self.frames={}
        self.sprites=Image.open('faces.png').convert('RGBA')
        self.enabled=True
        self.pet.root.after(60,self.tick)

    def configure(self):
        p=self.pet
        self.scale=p.size/1472
        self.wh=(p.pw,p.size)
        self.frames.clear();self.last=None
        im=p.image.convert('RGBA')
        def layer(points):
            mask=Image.new('L',im.size)
            ImageDraw.Draw(mask).polygon(points,fill=255)
            return mask
        # Boundaries follow negative space around each joint and the floating assistant.
        orb=layer([(120,410),(266,410),(321,506),(380,547),(373,692),(120,692)])
        head=layer([(251,20),(845,20),(846,464),(728,460),(673,532),(604,540),(577,516),(541,521),(536,539),(386,537),(310,496),(256,429)])
        def sprite(mask):
            obj=im.copy()
            obj.putalpha(ImageChops.multiply(mask,im.getchannel('A')))
            return obj
        body=sprite(ImageChops.invert(ImageChops.lighter(orb,head)))
        # Keep the bent elbow and chest hand on the same layer as the coat.
        brush=ImageDraw.Draw(body)
        brush.polygon([(539,510),(578,510),(577,522),(556,530),(540,523)],fill='#d89780')
        # The belt, glove cuff and hem hide the overlaps between rigid parts.
        def cut(points):
            mask=layer(points)
            piece=body.copy()
            piece.putalpha(ImageChops.multiply(mask,body.getchannel('A')))
            body.putalpha(ImageChops.multiply(ImageChops.invert(mask),body.getchannel('A')))
            return piece
        glove=cut([(212,742),(352,735),(376,756),(399,766),(427,790),
                   (416,807),(405,830),(405,850),(381,878),(319,936),(216,940)])
        boots=cut([(421,1165),(455,1170),(514,1167),(561,1164),(583,1168),
                   (655,1164),(668,1420),(410,1420)])
        legs=ImageDraw.Draw(boots)
        for x in (450,540):
            legs.rectangle((x,1112,x+82,1172),fill='#514444')
        coat=cut([(230,495),(866,495),(866,731),(692,746),(654,742),
                  (620,737),(603,729),(483,726),(470,740),(454,750),
                  (422,795),(348,775),(266,780)])
        # Extend the sleeve beneath the pivoting cuff, and the belt under the coat.
        ImageDraw.Draw(coat).polygon([(382,736),(438,753),(410,811),(358,778)],fill='#e7d0bf')
        ImageDraw.Draw(body).polygon([(475,707),(614,707),(620,741),(473,739)],fill='#443939')
        self.torso=self.part(coat,(315,483,870,824))
        self.skirt=self.part(body,(235,685,825,1200))
        self.boots=self.part(boots,(403,1090,677,1422))
        self.glove=self.part(glove,(201,705,457,970))
        self.orb=self.part(sprite(orb),(116,396,382,708))
        # Full heads in the atlas use a 627-pixel grid. Align eyes and jaw to the neck.
        atlas=self.sprites
        closed=atlas.crop((0,0,627,570))
        opened=atlas.crop((627,0,1254,570))
        # Blink sprites and speech sprites are combined independently.
        patch=im.crop((506,449,596,504)).resize((107,70),Image.Resampling.LANCZOS)
        for index,base in enumerate((opened,closed)):
            neutral=base.copy()
            neutral.paste(patch,(280,465))
            for vowel,rect,dims in [
                    ('rest',None,None),
                    ('a',(921,468,1000,534),(78,64)),
                    ('i',(923,1107,1004,1147),(68,29)),
                    ('e',(923,1107,1004,1147),(79,42)),
                    ('o',(317,1105,354,1145),(48,54)),
                    ('u',(317,1105,354,1145),(38,38)),
                    ('small',(921,468,1000,534),(51,34))]:
                face=neutral.copy()
                if rect:
                    mouth=atlas.crop(rect).resize(dims,Image.Resampling.LANCZOS)
                    face.paste(mouth,(333-dims[0]//2,495-dims[1]//2))
                self.frames[index,vowel]=self.part(face, (273,55,816,548),atlas=True)
        self.draw(clock(),True)

    def part(self,img,box,atlas=False):
        x,y,r,b=box
        if not atlas:img=img.crop(box)
        s=self.scale
        size=(round((r-x)*s),round((b-y)*s))
        return img.resize(size,Image.Resampling.LANCZOS),round(x*s),round(y*s)
    def greet(self):
        if clock()-self.greeting>9:self.greeting=clock()
    def draw(self,now,force=False):
        p=self.pet
        t=now-self.start
        g=p.g
        track=g.get('speech')
        mouth=track.shape(now) if track else 'rest'
        talking=track is not None and track.started is not None and 0<=now-track.started<track.duration
        if now>self.next_blink+.155:
            self.next_blink=now+(random.uniform(.12,.23) if random.random()<.07 else random.uniform(3.3,6.6))
        blink=int(0<=now-self.next_blink<=.155)
        if now>self.next_gesture:
            self.gesture=now;self.next_gesture=now+random.uniform(15,30)
        self.listening+=.18*(float(g['stream'] is not None)-self.listening)
        nod=now-self.gesture
        tilt=math.sin(pi*nod/3.1)**2 if 0<nod<3.1 else 0
        wave=now-self.greeting
        hello=sin(pi*wave/1.55)**2 if 0<wave<1.55 else 0
        # A planted stance. The hips transfer weight, the chest counterbalances,
        # and the loose hem and lowered wrist settle a little later.
        self.speaking+=.15*(float(talking)-self.speaking)
        s=self.scale
        breath=sin(t*1.46)
        shift=sin(t*.94)+.16*sin(t*1.71)
        listen=self.listening
        beat=self.speaking*sin(4.4*t)
        if not self.enabled:
            blink=0;shift=breath=listen=beat=tilt=hello=0
        weight=round((22*shift+6*listen)*s)
        dip=round((5*breath+8*hello+5*tilt+3*beat)*s)
        torso=round(2*(2.1*shift-3.2*listen+1.9*hello+.9*beat+.8*tilt))/2
        hem=round(2*(2.6*sin(t*.94-.42)+.65*breath+.55*hello))/2 if self.enabled else 0
        foot=round(2*(.85*shift+.25*listen))/2
        wrist=round(2*(-3.1*sin(t*.94-.58)+2.6*hello+1.3*tilt))/2 if self.enabled else 0
        pitch=1.25*sin(t*1.07)-3.8*listen+2.8*tilt+1.5*hello if self.enabled else 0
        dx=round(18*s*sin(t*1.12)) if self.enabled else 0
        dy=round(s*(37*sin(t*2.1)+11*sin(t*1.18)+(18*sin(t*4) if g['busy'] else 0))) if self.enabled else 0
        angle=round((pitch+torso*.72)*2)/2
        hy=round((4*breath+5*beat+7*hello)*s)
        key=(angle,torso,blink,mouth,weight,dip,hem,foot,wrist,hy,dx,dy)
        if not force and key==self.last:return
        self.last=key
        frame=Image.new('RGBA',self.wh)
        def put(part,xoff=0,yoff=0,rot=0,pivot=None):
            img,x0,y0=part
            if rot:
                # Rotate the rigid sprite at its anatomical pivot, retaining the outer corners.
                px,py=pivot[0]*s-x0,pivot[1]*s-y0
                ox,oy=img.width/2-px,img.height/2-py
                a=math.radians(rot)
                spun=img.rotate(rot,resample=Image.Resampling.BICUBIC,expand=True)
                x0+=round(px+math.cos(a)*ox+sin(a)*oy-spun.width/2)
                y0+=round(py-sin(a)*ox+math.cos(a)*oy-spun.height/2)
                img=spun
            frame.alpha_composite(img,(x0+xoff,y0+yoff))
        waist=(541,737)
        def joint(x,y):
            # Forward kinematics from the waist to each attachment.
            a=math.radians(torso)
            u,v=(x-waist[0])*s,(y-waist[1])*s
            return (weight+round((math.cos(a)-1)*u+sin(a)*v),
                    dip+round((math.cos(a)-1)*v-sin(a)*u))
        neck=joint(557,514)
        cuff=joint(397,771)
        put(self.boots,rot=foot,pivot=(536,1372))
        put(self.skirt,weight,dip,hem,waist)
        put(self.torso,weight,dip,torso,waist)
        put(self.glove,*cuff,torso+wrist,(397,771))
        put(self.frames[blink,mouth],neck[0],neck[1]+hy,angle,(557,514))
        put(self.orb,xoff=dx,yoff=dy)
        frame.putalpha(frame.getchannel('A').point(lambda a:255 if a>=120 else 0))
        p.photo=ImageTk.PhotoImage(frame)
        p.avatar.config(image=p.photo)
    def tick(self):
        p=self.pet
        active=p.active and not p.dragging
        if active:self.draw(clock())
        p.root.after((32 if p.g.get('speech') or clock()-self.greeting<1.7 else 48) if active else 175,self.tick)
