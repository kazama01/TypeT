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
pet.entryvar.set('Can you use Astra?');pet.send_text();pump()
assert astra_next and not astra_pending and pet.route.winfo_ismapped()
cancel_astra();assert not astra_next
parts=[dict(ja='こんにちは。',en='Hello.',delivery='calm')]
def handler(req):
    body=json.loads(req.content)
    assert body['model']==routing.LUNA and body['store']==False
    if 'tools' in body:
        assert body['tool_choice']=='required' and not body['parallel_tool_calls']
        assert {t['name'] for t in body['tools']}=={'request_current_screen','request_command','speak_reply'}
        return httpx.Response(200,json=dict(id='resp_test',object='response',created_at=1,status='completed',model=routing.LUNA,output=[dict(type='function_call',call_id='call_test',name='speak_reply',arguments=json.dumps(dict(parts=parts)))]))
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
pet.entryvar.set('Use Astra');pet.send_text()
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
pet.entryvar.set('Hey Astra, question');pet.send_text()
old=memory.chat;reset();gate.set();pump(1.5)
assert not astra_pending and not astra_notes and not speech
assert len(memory.turns(old))==3 and not memory.turns(memory.chat)
assert Memory(memory.path).chat==memory.chat
print('Pass: mocked Luna API, background voice, draft preserved, isolated history')
close()
