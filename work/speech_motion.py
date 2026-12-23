"""VOICEVOX mora timings and sound-level gates for the floating companion."""
import bisect,math,time

def synthesize(s,text,voice):
    q=s.create_audio_query(text,voice)
    cues=[]
    pos=q.pre_phoneme_length
    def add(length,shape):
        nonlocal pos
        if length and length>0:
            cues.append((pos,shape))
            pos+=length/q.speed_scale
    for phrase in q.accent_phrases:
        for mora in phrase.moras:
            v=mora.vowel
            shape={'a':'a','i':'i','u':'u','e':'e','o':'o'}.get(v,'rest')
            c=mora.consonant_length or 0
            if mora.consonant in ('m','p','b') or shape=='rest':
                add(c,'rest')
            else:
                add(c*.60,'small')
                add(c*.40,shape)
            add(mora.vowel_length,shape)
        if phrase.is_interrogative and phrase.moras and phrase.moras[-1].pitch>0:
            add(.15,shape)
        pause=phrase.pause_mora
        if pause:
            add(pause['vowel_length'] if isinstance(pause,dict) else pause.vowel_length,'rest')
    cues.append((pos,'rest'))
    return s.synthesis(q,voice), (pos+q.post_phoneme_length,cues)

class Speech:
    def __init__(self,samples,rate,track,captions=()):
        import numpy as np
        self.duration=len(samples)/rate
        self.started=None
        self.ends=[];self.shapes=[]
        if track and track[0]>0:
            for t,shape in track[1]:
                self.ends.append(t*self.duration/track[0])
                self.shapes.append(shape)
        # Measure the actual playback waveform in 20 ms frames, including whispers.
        block=max(1,round(rate*.02))
        sig=np.pad(samples.astype('float32'),(0,(-len(samples))%block))
        rms=np.sqrt(np.mean(sig.reshape(-1,block)**2,axis=1))
        # A quiet aside should still animate after a louder line.
        bounds=[round(stamp*rate/block) for stamp,_ in captions] or [0]
        bounds.append(len(rms))
        for a,b in zip(bounds,bounds[1:]):
            if b>a:rms[a:b]/=max(1,float(np.percentile(rms[a:b],92)))
        self.levels=rms
    def begin(self,latency):
        self.started=time.perf_counter()+min(.5,max(0,latency))
    def shape(self,now):
        t=now-self.started if self.started is not None else -1
        if t<0 or t>=self.duration:return 'rest'
        idx=min(len(self.levels)-1,int(t/.02))
        vol=max(self.levels[max(0,idx-1):idx+2])
        if vol<.045:return 'rest'
        if not self.ends:return 'a' if vol>.65 else 'e' if vol>.25 else 'small'
        j=bisect.bisect_right(self.ends,t+.016)-1
        if j<0:return 'rest'
        v=self.shapes[j]
        if v=='a' and vol<.23:return 'small'
        return v


def assemble(s,parts):
    # Keep VOICEVOX's natural lead-in and tail at each phrase boundary.
    import io,wave
    styles={'calm':47,'relaxed':48,'whisper':50}
    target=io.BytesIO()
    offset=0
    captions=[];cues=[]
    with wave.open(target,'wb') as output:
        for part in parts:
            wav,(estimate,shapes)=synthesize(s,part['ja'],styles[part['delivery']])
            with wave.open(io.BytesIO(wav)) as source:
                fmt=source.getparams()[:3]
                if not offset:
                    expected=fmt
                    output.setparams(source.getparams())
                if fmt!=expected:raise ValueError('Inconsistent voice formats')
                rate=fmt[2];count=source.getnframes()
                start=offset/rate
                captions.append((start,part))
                cues.append((start,'rest'))
                cues.extend((start+t*count/(rate*estimate),shape) for t,shape in shapes)
                output.writeframesraw(source.readframes(count))
                offset+=count
    return target.getvalue(),(offset/rate,cues),captions
