"""Short local acknowledgments in Type T's reserved speaking style."""
import hashlib,io,json,random,zipfile
from pathlib import Path

LINES={
    'idle':[
        ('今日は、何が一番うまくいきましたか？','What went best for you today?'),
        ('お茶にしますか。それとも、もうひと頑張り？','Tea break, or one more try?'),
        ('私にも、好きな音があるんです。雨の音です。','I have a favorite sound, too. Rain.'),
        ('次に作りたいもの、もう決めましたか？','Have you decided what you’d like to make next?'),
        ('肩の力、少し抜いてみませんか。','How about relaxing your shoulders a little?'),
        ('もし一日自由なら、何をしますか？','If you had a whole day to yourself, what would you do?'),
        ('好きなゲームの音楽、ひとつ教えてください。','Tell me a piece of game music you love.'),
        ('私の休憩ですか？　充電とは別に必要でしょうか。','A break for me? Do I need one besides charging?'),
        ('最近、ちょっと笑ったこと、ありますか？','What’s made you smile lately?'),
        ('お水、手の届くところにありますか？','Do you have water within reach?'),
        ('小さな達成でも、報告は歓迎しますよ。','I’m happy to hear about small wins, too.'),
        ('ひとつだけ魔法が使えたら、何に使いますか？','If you could cast one spell, what would you use it for?'),
        ('朝と夜、どちらが集中できますか？','Do you focus better in the morning or at night?'),
        ('静かな時間も、私は好きですよ。','I like these quiet moments, too.'),
        ('今日の気分を、色で表すと何色ですか？','If your mood were a color today, what would it be?'),
        ('猫型の助手も、ちょっと気になりますね。','I’m a little curious about having a cat-shaped assistant.'),
    ],
    'web':[
        ('調べてみますね。','Let me look that up.'),
        ('出典を確認します。','I’ll check the sources.'),
        ('では、検索しますね。','I’ll run a search, then.'),
        ('少し、お待ちください。','One moment, please.'),
        ('念のため、調べておきます。','I’ll check, just to be sure.'),
        ('資料を探してみますね。','I’ll look for a reference.'),
        ('確かめてきますね。','Let me go check.'),
        ('推測より、確認ですね。','Better to check than to guess.'),
    ],
    'astra':[
        ('少し考えますね。','Let me think about that.'),
        ('順番に整理します。','I’ll take it one step at a time.'),
        ('少し、時間をください。','Give me a little time, please.'),
        ('慎重に検討しますね。','I’ll think it through carefully.'),
        ('まず、要点を整理します。','I’ll sort out the main points first.'),
        ('少し掘り下げてみます。','I’ll look into it a little deeper.'),
        ('早合点は禁物ですね。','Best not to jump to conclusions.'),
        ('では、じっくり考えます。','Let me give that some thought.'),
    ],
    'work':[
        ('少々お待ちください。','Just a moment, please.'),
        ('はい、承りました。','Understood.'),
        ('今、進めています。','I’m working on it now.'),
        ('もう少しだけ、お待ちください。','Just a little longer, please.'),
        ('はい、対応中です。','I’m taking care of it.'),
        ('そのままで大丈夫です。','You can leave it with me.'),
        ('少しお時間をいただきます。','I’ll need a moment.'),
        ('お任せください。','Leave it to me.'),
    ],
}
PACK=Path(__file__).with_name('acknowledgments.zip')

class Rotation:
    def __init__(self,clips):
        self.clips=clips
        self.queue=[]
        self.last=None
    def next(self):
        if not self.queue:
            self.queue=self.clips.copy()
            random.shuffle(self.queue)
            if len(self.queue)>1 and self.queue[-1] is self.last:
                self.queue[0],self.queue[-1]=self.queue[-1],self.queue[0]
        self.last=self.queue.pop()
        return self.last

def load(render):
    pools={}
    output=io.BytesIO()
    try:old=zipfile.ZipFile(PACK)
    except (OSError,zipfile.BadZipFile):old=None
    changed=False
    with zipfile.ZipFile(output,'w') as pack:
        for kind,lines in LINES.items():
            clips=[]
            for ja,en in lines:
                part=dict(ja=ja,en=en,delivery='calm')
                key=hashlib.sha256(ja.encode()).hexdigest()
                try:
                    if not old:raise KeyError()
                    wav=old.read(key+'.wav')
                    track=json.loads(old.read(key+'.json'))
                except (KeyError,OSError,ValueError,zipfile.BadZipFile):
                    changed=True
                    try:clip=render([part])
                    except Exception:continue
                    wav,track=clip['audio'],clip['speech_track']
                pack.writestr(key+'.wav',wav)
                pack.writestr(key+'.json',json.dumps(track))
                clips.append(dict(**part,audio=wav,speech_track=track,captions=[(0,part)]))
            if clips:pools[kind]=Rotation(clips)
    if old:old.close()
    if changed:
        try:PACK.write_bytes(output.getvalue())
        except OSError:pass
    return pools
