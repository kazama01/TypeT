from pathlib import Path
exec(Path('test_pet_controls.py').read_text(encoding='utf8').split('def fake(')[0])
import httpx2 as httpx,json
from openai import OpenAI
sd.play=lambda *args:None
for prefix in ('/astra','Ask Astra','Hey, Astra!','ASK ASTRA:','Use Astra','Could you please use Astra'):
    assert routing.command(prefix+' question')==(True,'question')
for q in ('Ask Astral','is Astra working?','/astral','tell me about Astra',"Don't use Astra.",'How do I use Astra?'):
    assert routing.command(q)==(False,q)
assert routing.command('I wanted to test something. Can you use Astra?')==(True,'I wanted to test something')
assert routing.command('What is this? Please use Astra.')==(True,'What is this?')
assert routing.command('My game freezes. Use Astra to check the shader.')==(True,'My game freezes. Check the shader.')
assert routing.command('Why is the build failing use Astra')==(True,'Why is the build failing')
assert routing.command('My game freezes, could you ask Astra why?')==(True,'My game freezes. Why?')
assert routing.command('Unity crashes and I want you to use Astra to diagnose it')==(True,'Unity crashes. Diagnose it')
for q in ['I use Astra','I never use Astra','Do you use Astra?','Please do not use Astra','Explain "use Astra" to me','I do not want you to use Astra','How can you use Astra?']:
    assert routing.command(q)==(False,q),q
import web_lookup
assert web_lookup.query('What changed? Search online.',prefs.web_mode)=='What changed?'
assert web_lookup.query('I need help. Can you search online for Unity docs?',prefs.web_mode)=='I need help. Unity docs?'
assert web_lookup.query("Don't search online.",prefs.web_mode) is None
for refusal in ('Do not search online.',"Don't search the web.",'No web search.','Without browsing.'):
    assert web_lookup.query('What is the latest Unity version? '+refusal,'Automatic') is None
pet.entryvar.set('/astra');pet.send_text();pump()
assert astra_next and not astra_pending and pet.route.winfo_ismapped()
cancel_astra();assert not astra_next
parts=[dict(ja='こんにちは。',en='Hello.',delivery='calm')]
def handler(req):
    body=json.loads(req.content)
    assert body['model']==routing.LUNA and body['store']==False
    if 'tools' in body:
        assert body['tool_choice']=='required' and not body['parallel_tool_calls']
        assert {t['name'] for t in body['tools']}=={'request_current_screen','request_command','speak_reply'}
        text=json.loads(body['input'][0]['content'][0]['text'].splitlines()[-1])['current']
        name,args='speak_reply',dict(parts=parts)
        if text in ('Use Astra','Hey Astra, question','Search the web for its release date.'):
            action='astra' if 'Astra' in text else 'web'
            name,args='request_command',dict(action=action,argument='',intent='direct',evidence=text)
        return httpx.Response(200,json=dict(id='resp_test',object='response',created_at=1,status='completed',model=routing.LUNA,output=[dict(type='function_call',call_id='call_test',name=name,arguments=json.dumps(args))]))
    assert body['text']['format']['strict']
    return httpx.Response(200,json=dict(id='resp_test',object='response',created_at=1,status='completed',model=routing.LUNA,output=[dict(type='message',id='msg_test',role='assistant',status='completed',content=[dict(type='output_text',text=json.dumps(dict(parts=parts)),annotations=[])])]))
routing.configured_key=lambda:'test-only'
routing._client=OpenAI(api_key='test-only',http_client=httpx.Client(transport=httpx.MockTransport(handler)))
gate=threading.Event()
def fake(cli,data,image):
    assert data['text']=='question'
    assert gate.wait(15)
    return 'notes'
routing.investigate=fake
pet.entryvar.set('Use Astra');pet.send_text();idle()
pet.entryvar.set('question');pet.send_text()
assert not astra_next and 'Working' in route_info.get()
assert astra_pending and not busy and not field.get()
pet.entryvar.set('normal');pet.send_text();idle()
assert len(memory.turns(memory.chat))==1 and speech
pet.entryvar.set('draft');gate.set();pump(.3)
stop();pump(1.5)
assert not astra_pending and field.get()=='draft' and astra_notes=='notes'
assert 'Astra' in route_info.get() and 'Luna API' in route_info.get()
assert len(memory.turns(memory.chat))==2
stop();gate.clear()
pet.entryvar.set('Hey Astra, question');pet.send_text();idle()
old=memory.chat;reset();gate.set();pump(1.5)
assert not astra_pending and not astra_notes and not speech
assert len(memory.turns(old))==3 and not memory.turns(memory.chat)
assert Memory(memory.path).chat==memory.chat
from unittest.mock import patch
with patch.object(engine,'reply') as reply:
    pet.entryvar.set("What's the latest? Don't search online.")
    submit(requested_route='web')
    assert not astra_pending and not reply.called
    def failed_audio(data,on_text):
        on_text(dict(en='Subtitle only',ja='字幕'))
        raise RuntimeError('synthesis unavailable')
    reply.side_effect=failed_audio
    pet.entryvar.set('hello');pet.send_text();idle()
    assert en['text']=='Subtitle only' and not memory.turns(memory.chat)
    reply.side_effect=None
    reply.return_value=dict(en='Hello',ja='こんにちは',audio=Path('47-0.wav').read_bytes())
    submit();idle()
    assert len(memory.turns(memory.chat))==1
from PIL import Image
with patch.object(routing,'deliver') as decide,patch.object(engine,'reply') as answer:
    preview(Image.new('RGB',(20,20)))
    field.delete(0,'end');field.insert(0,'/astra read this image')
    decide.return_value=(dict(processing='local_only',allow_upload=False),'Screen requested')
    submit();idle()
    assert not astra_pending and shot and not answer.called
    assert decide.call_args.kwargs['context_check'] and decide.call_args.args[2] is None
    decide.return_value=(dict(processing='cloud',allow_upload=True),'Screen requested')
    answer.return_value=dict(en='Hello',ja='こんにちは',audio=Path('47-0.wav').read_bytes())
    submit();idle()
    deadline=time.monotonic()+8
    while astra_pending and time.monotonic()<deadline:pump(.1)
    assert not astra_pending and not shot and not field.get() and answer.call_count==1
    assert answer.call_args.args[0]['astra'] and answer.call_args.args[1]
    stop()
print('Pass: mocked Luna API, background voice, draft preserved, isolated history')
from dataclasses import replace
from unittest.mock import patch
prefs=replace(prefs,web_mode='Automatic')
followup='Search the web for its release date.'
topic='Tell me about Unity 6.'
expected="Unity 6's release date."
recent=[dict(user='Unrelated private turn'),dict(user=topic,en='Private reply')]
with patch.object(web_lookup,'run',return_value=(parts,[],1)) as search, \
     patch.object(routing.spending,'web_calls'),patch.object(messagebox,'askyesno',return_value=False) as ask:
    engine.reply(dict(text=followup,history=recent,web=True))
    search.assert_called_once_with(engine.cli,'Search the web for '+expected,routing.LUNA)
    search.reset_mock()
    reset();pump()
    pet.entryvar.set(followup);pet.send_text();idle()
    assert not astra_pending and 'Include the name' in status['text']
    memory.save(memory.chat,'Unrelated private turn',parts[0])
    memory.save(memory.chat,topic,parts[0])
    pet.entryvar.set(followup);pet.send_text();idle()
    assert ask.call_args.args[1].endswith('\n\n'+expected)
    search.assert_not_called()
    ask.return_value=True
    pet.entryvar.set(followup);pet.send_text();idle()
    deadline=time.monotonic()+8
    while astra_pending and time.monotonic()<deadline:pump(.1)
    assert not astra_pending
    search.assert_called_once_with(engine.cli,expected,routing.LUNA)
    assert web_lookup.standalone('Unity news',recent)=='Unity news'
    assert web_lookup.standalone('What time is it in Tokyo?',recent)=='What time is it in Tokyo?'
    assert web_lookup.standalone('Unity and its price',recent)=='Unity and its price'
    assert web_lookup.standalone('How much does it cost?',recent)=='How much does Unity 6 cost?'
    assert web_lookup.standalone('its price',[dict(user='Compare Unity and Unreal')]) is None
    assert web_lookup.standalone('its price',[dict(user='My password is hidden')]) is None
close()
