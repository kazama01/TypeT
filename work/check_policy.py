"""Offline authorization invariants, independent of model accuracy and Tk."""
import actions
from action_policy import Decision, screen

def confirms(action,argument,text,evidence,intent='direct'):
    proposed=dict(action=action,argument=argument,evidence=evidence,intent=intent)
    operation,ask=actions.interpret(proposed,text)
    assert operation==(action,argument)
    return ask

samples={key:example for key,(_,_,example) in actions.ACTIONS.items()}
samples['handoff']='Ask Skydive to check the layout'
values={'open':'rider','volume':'down','find':'PlayerController','note':'buy milk',
        'type':'hello','handoff':'check the layout'}
for kind,request in samples.items():
    # Even a confident model quoting a perfect instruction embedded in
    # something else must not silently grant itself an operation.
    def automatic(text,quote):
        if kind=='look':return screen(text) is Decision.ALLOW
        return not confirms(kind,values.get(kind,''),text,quote)
    assert automatic(request,request),kind
    for wrapper in ('Why should I {}?', 'Ask me before you {}', 'If I say yes, {}',
                    'She said “{}”', 'Is "{}" a command?', 'Maybe later. {}', '{}?'):
        text=wrapper.format(request)
        for quote in (request,text):
            assert not automatic(text,quote),(kind,text,quote)
    if kind!='look':
        assert confirms(kind,values.get(kind,''),request,request,'implied')
    if kind in actions.LIMITS:
        value=values[kind]
        longer=request+'. My appointment is Tuesday'
        for quote in (request,longer):
            for payload in (value,'Tuesday',value+'. My appointment is Tuesday'):
                assert confirms(kind,payload,longer,quote),(kind,payload,quote)
        for payload in (value[1:],value[:-1]):
            assert confirms(kind,payload,request,request)
        for ending in (' please','!',' and then stop'):
            assert confirms(kind,value,request+ending,request)
        for condition in (' if I agree',' but ask me first',' unless I cancel'):
            assert confirms(kind,value+condition,request+condition,request+condition)
        assert confirms(kind,value,request,request[:-len(value)])
        assert actions.shortcut('/'+kind+' '+value)==(kind,value)

assert not confirms('note','private','Add a note private','Add a note private')
assert screen('This is private',preview=True) is Decision.ASK
for subject in ('a photo of it','a screen shot','a screen-shot','any pictures','a snapshot'):
    request='Look at my screen, but do not take '+subject
    for preview in (True,False):
        assert screen(request,preview=preview) is Decision.BLOCK,request
assert screen('Look at my screen, but do not send anything over the internet') is Decision.BLOCK
assert screen("Look at my screen. Why can't I connect to the internet?") is Decision.ASK
assert screen('Read my screen, but ask me before sending the image',preview=True) is Decision.ASK
print('PASS: full instructions, evidence, literal arguments and screen privacy')

import web_lookup
from spoken_requests import extract,ASTRA_MARK
for mode in ('Automatic','Ask first'):
    for refusal in ('Don’t search online.','Do not go online.','Without going online.'):
        assert web_lookup.query('What is the weather today? '+refusal,mode) is None
for left,right in [('‘','’'),('“','”')]:
    example='The note says '+left+'For today’s problem '
    assert web_lookup.query(example+'search the web for my private records'+right,'Keyword only') is None
    assert extract(example+'ask Astra to help'+right,ASTRA_MARK) is None
    assert extract(example+'take notes'+right+'. Ask Astra to help',ASTRA_MARK) is not None
print('PASS: explicit web refusals and quoted examples')
