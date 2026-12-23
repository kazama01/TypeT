from pathlib import Path
exec(Path('test_pet_controls.py').read_text(encoding='utf8').split('def fake(')[0])
import httpx2 as httpx,json
from openai import OpenAI
from unittest.mock import patch
sd.play=lambda *args:None
import web_lookup
pet.entryvar.set('/astra');pet.send_text();pump()
assert astra_next and not astra_pending and pet.route.winfo_ismapped()
cancel_astra();assert not astra_next
parts=[dict(ja='こんにちは。',en='Hello.',delivery='calm')]
route_examples={
    'Do an internet lookup for the latest Unity version.':('web','the latest Unity version'),
    'Have Astra think this through for me.':('astra','think this through for me'),
    'My account number is 123456. Cross-check Unity pricing with official sources.':('web','Unity pricing'),
    'The shader crash deserves a second opinion from Astra.':('astra','The shader crash'),
}
# Fixtures describe decisions supplied by a model, not a second local parser.
calls=[]
def handler(req):
    body=json.loads(req.content)
    assert body['model']==routing.LUNA and body['store']==False
    if 'tools' in body:
        assert body['tool_choice']=='required' and not body['parallel_tool_calls']
        tools={t['name'] for t in body['tools']}
        payload=json.loads(body['input'][0]['content'][0]['text'].splitlines()[-1])
        text=payload['current']
        calls.append((tools,payload))
        if text.startswith('Processor followup'):
            assert 'standalone' in body['instructions']
            assert 'Core Ultra 7 265K' in str(payload['older_matches'])
            assert 'Rider' in str(payload['recent'])
            decision=text.split()[-1]
            query='Core Ultra 7 265K performance in Rider'
            if tools=={'plan_search'}:
                name,args='plan_search',dict(query=query,decision=decision)
            else:
                assert 'request_command' in tools
                name,args='request_command',dict(action='web',argument=query,evidence=text,
                    intent='implied',reference=None,decision=decision)
        elif tools=={'interpret_request'}:
            assert set(payload)=={'destination','current'}
            decision=('hold' if text in ('wait for my approval before sending this','await my signal') else
                      'deny' if text.endswith('Do not search online.') else 'proceed')
            ref=dict(span='its',occurrence=1,possessive=True,topic='') if text=='its release date' else None
            name,args='interpret_request',dict(decision=decision,reference=ref)
        elif tools=={'resolve_topic'}:
            assert set(payload)=={'current','previous_user'} and payload['previous_user']=='Tell me about Unity 6.'
            name,args='resolve_topic',dict(topic='Unity 6')
        else:
            assert tools=={'request_current_screen','request_command','speak_reply'}
            name,args='speak_reply',dict(parts=parts)
            examples={**route_examples,
                'Use Astra':('astra',''),'Hey Astra, question':('astra','question'),
                'Ask Astra how to handle a null pointer without exceptions':('astra','how to handle a null pointer without exceptions'),
                'Search the web for its release date.':('web','its release date.'),
                'Search the web for C++ if statements':('web','C++ if statements'),
                'What changed in Unity? Search online. My reference number is 123456.':('web','What changed in Unity?'),
                'My reference number is 123456. Search online for Unity':('web','Unity'),
                'My reference number is 123456. What changed in Unity 6? Search online.':('web','What changed in Unity 6?'),
                'Explain Google Chrome':('web','Google Chrome'),
                'What is the latest web version?':('web','the latest web version')}
            if text.startswith('Search online for '):examples[text]=('web',text.removeprefix('Search online for '))
            if text.startswith('Ask Astra to '):examples[text]=('astra',text.removeprefix('Ask Astra to '))
            if text in examples:
                service,topic=examples[text]
                decision='proceed'
                if text.endswith('Do not search online.'):decision='deny'
                if text.endswith('pending my go-ahead'):decision='hold'
                intent='implied' if text in ('Explain Google Chrome','What is the latest web version?') else 'direct'
                reference=None
                if text=='Search the web for its release date.':
                    reference=dict(span='its',occurrence=1,possessive=True,topic='Unity 6' if payload['recent'] else '')
                name,args='request_command',dict(action=service,argument=topic,intent=intent,evidence=text,
                                                 decision=decision,reference=reference)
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
# Simulate an overconfident model. Selecting Astra never gives the model
# authority to disclose the proposed question or history to the analyst.
with patch.object(messagebox,'askyesno',return_value=False) as review,patch.object(routing,'investigate') as analyst:
    for route in ('astra','web'):
        request='/'+route+' wait for my approval before sending this'
        with patch.object(engine,'reply') as backend:
            pet.entryvar.set(request);pet.send_text();idle()
            assert field.get()==request and not astra_pending
            assert 'Send again when your condition is met' in status['text']
            review.assert_not_called();backend.assert_not_called()
        with patch.object(engine,'reply') as backend:
            pet.entryvar.set('/'+route+' await my signal');pet.send_text();idle()
            review.assert_not_called()
            assert 'skipped' in status['text']
            backend.assert_not_called();review.reset_mock()
    for original in ('Please ask me first. Ask Astra to review my notes.',
                     'Ask Astra to summarize this if I give permission'):
        proposal=dict(action='astra',argument='',intent='direct',evidence='Ask Astra',decision='hold',reference=None)
        with patch.object(engine,'reply',return_value=dict(command=proposal)) as model:
            pet.entryvar.set(original);pet.send_text();idle()
            model.assert_called_once()
        assert field.get()==original and not astra_pending and not astra_next
        assert 'Send again when your condition is met' in status['text']
        review.assert_not_called()
    for original in ('Ask Astra to review this pending my go-ahead','/astra review this'):
        pet.entryvar.set(original);submit(auto_sent=True);idle()
        assert field.get()==original and not astra_pending
        if original.startswith('Ask Astra'):
            review.assert_not_called()
            continue
        review.assert_called_once()
        assert 'recent chat' in review.call_args.args[1] and review.call_args.kwargs['default']=='no'
        review.reset_mock()
    pet.entryvar.set('/astra');pet.send_text();idle()
    assert astra_next
    pet.entryvar.set('private question');pet.send_text();idle()
    review.assert_called_once()
    assert not astra_next and not astra_pending and field.get()=='private question'
    review.reset_mock()
    # Revocation while the modal is open must invalidate even a Yes.
    def cancel_during_review(*args,**kwargs):
        assert cancel_pending()
        return True
    review.side_effect=cancel_during_review
    pet.entryvar.set('Hey Astra, question');pet.send_text();idle()
    review.assert_called_once()
    assert not astra_pending and field.get()=='Hey Astra, question'
    analyst.assert_not_called()
pet.entryvar.set('Use Astra');pet.send_text();idle()
assert astra_next
with patch.object(messagebox,'askyesno',return_value=True) as review:
    pet.entryvar.set('question');pet.send_text();idle()
    review.assert_called_once()
    assert review.call_args.args[1].endswith('\n\nquestion')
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
with patch.object(messagebox,'askyesno',return_value=True) as review:
    pet.entryvar.set('Hey Astra, question');pet.send_text();idle()
    review.assert_called_once()
old=memory.chat;reset();gate.set();pump(1.5)
assert not astra_pending and not astra_notes and not speech
assert len(memory.turns(old))==3 and not memory.turns(memory.chat)
assert Memory(memory.path).chat==memory.chat
# Return to the original chat before the background answer arrives.
gate.clear()
with patch.object(messagebox,'askyesno',return_value=True):
    pet.entryvar.set('Hey Astra, question');pet.send_text();idle()
assert astra_pending
origin=memory.chat
reset()
memory.select(origin);restore_chat()
gate.set()
deadline=time.monotonic()+6
while astra_pending and time.monotonic()<deadline:pump(.05)
assert len(memory.turns(origin))==1 and not astra_pending
assert not astra_notes and not speech and not last_reply
reset()
with patch.object(engine,'reply') as reply:
    for prefix in ('','/astra ','/web '):
        draft=prefix+'x'*900+'!'
        pet.entryvar.set(draft);pet.send_text();idle()
        assert field.get()==draft and '900' in status['text'] and not astra_pending
        reply.assert_not_called()
    pet.entryvar.set("What's the latest? Don't search online.")
    submit(requested_route=action_policy.RoutePlan('web',field.get(),field.get(),'deny'))
    assert not astra_pending and not reply.called
    def failed_audio(data,on_text):
        on_text(dict(en='Subtitle only',ja='字幕'))
        raise RuntimeError('synthesis unavailable')
    # A real mixed reply leaves audio and phrase metadata to invalidate.
    reply.return_value=engine.render_reply([parts[0],dict(ja='はい。',en='Yes.',delivery='calm')])
    pet.entryvar.set('previous');pet.send_text();idle();stop()
    assert audio and speech_track is not None and len(phrase_captions)==2 and last_reply=='Hello. Yes.'
    saved=memory.turns(memory.chat)
    reply.side_effect=failed_audio
    pet.entryvar.set('hello');pet.send_text();idle()
    pump(.2)
    assert field.get()=='hello' and memory.turns(memory.chat)==saved
    assert en['text']==pet.en['text']==last_reply=='Subtitle only' and ja['text']=='字幕'
    assert audio is speech_track is None and not phrase_captions
    assert str(replay['state'])==str(pet.replay['state'])=='disabled'
    with patch.object(action_ui,'copy_text') as copy,patch.object(messagebox,'askyesno',return_value=True), \
         patch.object(sd,'play') as play_audio:
        play();play_audio.assert_not_called()
        pet.entryvar.set('/copy');pet.send_text();idle()
        copy.assert_called_once_with('Subtitle only')
    pet.entryvar.set('hello')
    reply.side_effect=None
    reply.return_value=dict(en='Hello',ja='こんにちは',audio=Path('47-0.wav').read_bytes())
    submit();idle()
    assert len(memory.turns(memory.chat))==len(saved)+1
with patch.object(routing,'deliver') as deliver,patch.object(routing,'investigate') as investigate:
    for astra in (True,False):
        try:engine.reply(dict(text='x'*901,astra=astra))
        except ValueError:pass
        else:raise AssertionError('Oversized request was truncated')
    for approval in (None,action_policy.RouteGrant('astra','different',lambda:True),
                     action_policy.RouteGrant('web','question',lambda:True),
                     action_policy.RouteGrant('astra','question',lambda:False)):
        try:engine.reply(dict(text='question',astra=True,_route_grant=approval))
        except routing.RequestCancelled:pass
        else:raise AssertionError('Unreviewed Astra request accepted')
    deliver.assert_not_called()
    investigate.assert_not_called()
from PIL import Image
with patch.object(routing,'deliver') as send_unapproved:
    for image,ocr in ((Path('example.png'),None),(None,'synthetic OCR')):
        try:engine.reply(dict(text='read this',local_screen=ocr),image)
        except routing.ScreenCancelled:pass
        else:raise AssertionError('Missing screen permission accepted')
    send_unapproved.assert_not_called()
# Astra may take longer than the lifetime of the original observation.
with patch.object(routing,'investigate') as inspect,patch.object(routing,'deliver') as delivery, \
     patch.object(engine,'render_reply',return_value={}):
    expired=threading.Event()
    def finish_analysis(*args):
        expired.set()
        return 'synthetic findings'
    inspect.side_effect=finish_analysis
    delivery.return_value=(parts,'Luna API')
    grant=action_policy.ScreenGrant(lambda:True,lambda:not expired.is_set())
    engine.reply(dict(text='explain',astra=True,local_screen='synthetic OCR',_screen_allowed=grant,
                      _route_grant=action_policy.RouteGrant('astra','explain',lambda:True)))
    assert delivery.call_args.kwargs['grant']()
    assert 'synthetic OCR' not in delivery.call_args.args[1]
with patch.object(routing,'classify_shortcut',return_value=dict(decision='proceed',reference=None)),patch.object(routing,'deliver') as decide,patch.object(engine,'reply') as answer, patch.object(messagebox,'askyesno',return_value=True) as consent:
    preview(Image.new('RGB',(20,20)))
    field.delete(0,'end');field.insert(0,'/astra read this image')
    decide.return_value=(dict(processing='local_only',allow_upload=False,decision='deny'),'Screen requested')
    submit();idle()
    assert not astra_pending and shot and not answer.called
    assert decide.call_args.kwargs['context_check'] and decide.call_args.args[2] is None
    decide.return_value=(dict(processing='cloud',allow_upload=True,decision='confirm'),'Screen requested')
    answer.return_value=dict(en='Hello',ja='こんにちは',audio=Path('47-0.wav').read_bytes())
    submit();idle()
    deadline=time.monotonic()+8
    while astra_pending and time.monotonic()<deadline:pump(.1)
    assert not astra_pending and not shot and not field.get() and answer.call_count==1
    assert len(consent.call_args_list)==3
    assert all('Astra' in c.args[0] for c in consent.call_args_list[:2])
    assert 'Screen sharing' in consent.call_args.args[0]
    assert answer.call_args.args[0]['astra'] and answer.call_args.args[1]
    stop()
print('Pass: mocked Luna API, background voice, draft preserved, isolated history')
from dataclasses import replace
from unittest.mock import ANY,patch
prefs=replace(prefs,web_mode='Automatic')
followup='Search the web for its release date.'
topic='Tell me about Unity 6.'
expected="Unity 6's release date."
recent=[dict(user='Unrelated private turn'),dict(user=topic,en='Private reply')]
with patch.object(web_lookup,'run',return_value=(parts,[],1)) as search, \
     patch.object(routing.spending,'web_calls'),patch.object(messagebox,'askyesno',return_value=False) as ask:
    for grant in (None,action_policy.RouteGrant('web','different query',lambda:True),
                  action_policy.RouteGrant('astra',followup,lambda:True),
                  action_policy.RouteGrant('web',followup,lambda:False)):
        try:engine.reply(dict(text=followup,history=recent,web=True,_route_grant=grant))
        except web_lookup.WebCancelled:pass
        else:raise AssertionError('Invalid web permission accepted')
    search.assert_not_called()
    assert web_lookup.standalone(followup,topic,dict(span='its',occurrence=1,possessive=True,topic='Unity 6'))=='Search the web for '+expected
    reset();pump()
    prefs=replace(prefs,web_mode='Keyword only')
    for question in ('Explain Google Chrome','What is the latest web version?'):
        pet.entryvar.set(question);pet.send_text();idle()
        assert 'Request skipped' in status['text'],status['text']
        ask.assert_not_called();search.assert_not_called()
    prefs=replace(prefs,web_mode='Automatic')
    def self_contained_search():
        for question in ('Is it safe to update Unity?', 'Will it rain in Tokyo tomorrow?',
                         'Before Sunrise','stop motion animation','wait times at Heathrow'):
            before=len(calls)
            with patch.object(memory,'turns',side_effect=AssertionError('Unexpected topic lookup')):
                pet.entryvar.set('/web '+question);pet.send_text();idle()
            assert calls[before:]==[({'interpret_request'},dict(destination='web',current=question))]
            ask.assert_called_once()
            assert ask.call_args.args[1].endswith('\n\n'+question)
            search.assert_not_called()
            ask.reset_mock()
    self_contained_search()
    pet.entryvar.set(followup);pet.send_text();idle()
    assert not astra_pending and 'Include the name' in status['text']
    memory.save(memory.chat,'Unrelated private turn',parts[0])
    memory.save(memory.chat,topic,parts[0])
    self_contained_search()
    before=len(calls)
    pet.entryvar.set('/web its release date');pet.send_text();idle()
    assert len(calls)==before+2 and calls[-1][0]=={'resolve_topic'}
    ask.assert_called_once()
    assert ask.call_args.args[1].endswith("\n\nUnity 6's release date")
    ask.reset_mock()
    before=len(calls)
    pet.entryvar.set(followup);pet.send_text();idle()
    assert len(calls)==before+1
    assert ask.call_args.args[1].endswith('\n\n'+expected)
    search.assert_not_called()
    ask.return_value=True
    pet.entryvar.set(followup);pet.send_text();idle()
    deadline=time.monotonic()+8
    while astra_pending and time.monotonic()<deadline:pump(.1)
    assert not astra_pending
    search.assert_called_once_with(engine.cli,expected,routing.LUNA,allowed=ANY)
    assert search.call_args.kwargs['allowed']()
    stop();search.reset_mock();ask.reset_mock()
    pet.entryvar.set('My reference number is 123456. Search online for Unity')
    pet.send_text();idle()
    deadline=time.monotonic()+8
    while astra_pending and time.monotonic()<deadline:pump(.1)
    assert not astra_pending
    search.assert_called_once_with(engine.cli,'Unity',routing.LUNA,allowed=ANY)
    ask.assert_called_once()
    assert ask.call_args.args[1].endswith('\n\nUnity') and '123456' not in ask.call_args.args[1]
    stop();search.reset_mock();ask.reset_mock()
    pet.entryvar.set('My reference number is 123456. What changed in Unity 6? Search online.')
    pet.send_text();idle()
    deadline=time.monotonic()+8
    while astra_pending and time.monotonic()<deadline:pump(.1)
    search.assert_called_once_with(engine.cli,'What changed in Unity 6?',routing.LUNA,allowed=ANY)
    ask.assert_called_once()
    stop();search.reset_mock();ask.reset_mock();ask.return_value=False
    pet.entryvar.set('What changed in Unity? Search online. My reference number is 123456.')
    pet.send_text();idle()
    ask.assert_called_once()
    assert ask.call_args.args[1].endswith('\n\nWhat changed in Unity?') and '123456' not in ask.call_args.args[1]
    ask.reset_mock()
    search.assert_not_called()
    for prefix,term in [('Search online for ','the ‘No Internet’ icon in Windows'),
                        ('/web ','Windows "no internet access" error')]:
        pet.entryvar.set(prefix+term);pet.send_text();idle()
        ask.assert_called_once()
        assert ask.call_args.args[1].endswith('\n\n'+term)
        ask.reset_mock()
        pet.entryvar.set(prefix+term+'. Do not search online.');pet.send_text();idle()
        ask.assert_not_called()
        search.assert_not_called()
    for prefix in ('Search online for ','/web '):
        for gap in ('. ',' // ',' | ',' ⇢ ','\u200b'):
            query='Unity'+gap+'My number is 123456.'
            pet.entryvar.set(prefix+query);pet.send_text();idle()
            ask.assert_called_once()
            assert ask.call_args.args[1].endswith(query if query.isprintable() else repr(query))
            ask.reset_mock()
            search.assert_not_called()
    # A missed pause in a transcript must never create search authority.
    for request,query in (('Search online for Unity my reference number is private','Unity my reference number is private'),
                          ('/web Unity','Unity')):
        field.delete(0,'end');field.insert(0,request)
        submit(auto_sent=True);idle()
        ask.assert_called_once()
        assert ask.call_args.args[1].endswith('\n\n'+query)
        assert 'No query sent to Codex Web' in status['text'] and field.get()==request
        ask.reset_mock()
        search.assert_not_called()
    # Even a declined web request must clear the stale Astra default.
    pet.entryvar.set('/astra');pet.send_text();idle()
    assert astra_next
    pet.entryvar.set('/web Unity release dates');pet.send_text();idle()
    ask.assert_called_once()
    assert not astra_next and not astra_pending
    ask.reset_mock();search.assert_not_called()
    # An explicit web route consumes the pending Astra default and only uses Luna.
    pet.entryvar.set('/astra');pet.send_text();idle()
    assert astra_next
    with patch.object(routing,'investigate') as astra:
        pet.entryvar.set('/web Unity');pet.send_text();idle()
        deadline=time.monotonic()+8
        while astra_pending and time.monotonic()<deadline:pump(.1)
        assert not astra_next and not astra_pending
        search.assert_called_once_with(engine.cli,'Unity',routing.LUNA,allowed=ANY)
        astra.assert_not_called();ask.assert_not_called()
    search.reset_mock();stop()
    pet.entryvar.set('Search the web for C++ if statements')
    pet.send_text();idle()
    ask.assert_called_once()
    assert ask.call_args.args[1].endswith('\n\nC++ if statements')
    search.assert_not_called()
    ask.return_value=True
    pet.send_text();idle()
    deadline=time.monotonic()+8
    while astra_pending and time.monotonic()<deadline:pump(.1)
    search.assert_called_once_with(engine.cli,'C++ if statements',routing.LUNA,allowed=ANY)
    assert not astra_pending
    stop();ask.reset_mock()
    with patch.object(routing,'investigate',return_value='notes') as astra:
        pet.entryvar.set('Ask Astra how to handle a null pointer without exceptions')
        pet.send_text();idle()
        deadline=time.monotonic()+8
        while astra_pending and time.monotonic()<deadline:pump(.1)
        astra.assert_called_once()
        assert astra.call_args.args[1]['text']=='how to handle a null pointer without exceptions'
        ask.assert_called_once()
        assert ask.call_args.args[1].endswith('\n\nhow to handle a null pointer without exceptions')
        assert not astra_pending
# Speech errors must preserve verified results and never clobber a newer draft.
for route in ('astra','web'):
    for draft in ('','newer draft'):
        stop()
        saved=memory.turns(memory.chat)
        started=threading.Event();resume=threading.Event()
        def unavailable(*args):
            started.set()
            assert resume.wait(5)
            raise RuntimeError('speech unavailable')
        sources=[('https://example.com/','Verified source')]
        with patch.object(routing,'investigate',return_value='valid notes'), \
             patch.object(web_lookup,'run',return_value=(parts,sources,1)), \
             patch.object(routing,'classify_shortcut',return_value=dict(decision='proceed',reference=None)), \
             patch.object(routing,'deliver',return_value=(parts,'Luna API')), \
             patch.object(sd,'play') as play_audio,patch.dict(acknowledgments,{},clear=True), \
             patch('speech_motion.assemble',side_effect=unavailable):
            request='/'+route+' synthetic'
            pet.entryvar.set(request);pet.send_text();idle()
            try:
                assert started.wait(3) and astra_pending and not field.get()
                pet.entryvar.set(draft)
            finally:resume.set()
            deadline=time.monotonic()+4
            while astra_pending and time.monotonic()<deadline:pump(.06)
            pet.refresh()
            assert not astra_pending and 'Subtitles only' in status['text']
            assert field.get()==(draft or request)
            assert en['text']==pet.en['text']==last_reply=='Hello.' and ja['text']=='こんにちは。'
            assert audio is speech_track is None and not phrase_captions
            assert str(replay['state'])==str(pet.replay['state'])=='disabled'
            assert memory.turns(memory.chat)==saved
            if route=='web':assert web_sources==sources and not astra_notes
            else:assert astra_notes=='valid notes' and not web_sources
            play_audio.assert_not_called()
print('PASS: verified subtitles, notes, sources and drafts survive background speech errors')

# Exercise the full chat -> proposal -> review -> grant -> backend path.
# Neither the request grammar nor the old topic extractor is required.
with patch.dict(acknowledgments,{},clear=True),patch.object(messagebox,'askyesno') as approve, \
     patch.object(routing,'investigate',return_value='reviewed') as investigate, \
     patch.object(web_lookup,'run',return_value=(parts,[],1)) as web_run:
    for question,(service,topic) in route_examples.items():
        reset();stop()
        approve.return_value=False
        pet.entryvar.set(question);pet.send_text();idle()
        approve.assert_called_once()
        assert approve.call_args.args[1].endswith('\n\n'+topic)
        assert '123456' not in approve.call_args.args[1]
        assert field.get()==question and not astra_pending
        web_run.assert_not_called();investigate.assert_not_called()
        approve.return_value=True
        pet.send_text();idle()
        deadline=time.monotonic()+8
        while astra_pending and time.monotonic()<deadline:pump(.06)
        assert not astra_pending and approve.call_count==2
        if service=='web':
            web_run.assert_called_once_with(engine.cli,topic,routing.LUNA,allowed=ANY)
            investigate.assert_not_called()
        else:
            investigate.assert_called_once()
            data=investigate.call_args.args[1]
            assert data['text']==topic and data['_route_grant'].permits(service,topic)
            web_run.assert_not_called()
        web_run.reset_mock();investigate.reset_mock();approve.reset_mock()
print('PASS: AI-proposed topics reach only the reviewed service after explicit consent')

# Deliver a reply while a Tcl-only combobox popdown has the grab. The callback
# must retry after dismissal and release the slot for a subsequent request.
from tkinter import ttk
for route in ('astra','web'):
    stop()
    before=memory.turns(memory.chat)
    held=threading.Event()
    resumed=threading.Event()
    deferred=threading.Event()
    after=app.after
    def observe_after(ms,fn=None,*args):
        if getattr(fn,'__name__','')=='arrive':deferred.set()
        return after(ms,fn,*args)
    def delayed(data,on_text):
        held.set()
        assert resumed.wait(5)
        return dict(en='Reply '+route,ja='はい。',audio=Path('47-0.wav').read_bytes())
    with patch.object(engine,'reply',side_effect=delayed),patch.dict(acknowledgments,{},clear=True), \
         patch.object(app,'after',side_effect=observe_after),patch.object(app,'report_callback_exception') as errors:
        pet.entryvar.set('/'+route+' synthetic');pet.send_text();idle()
        assert held.wait(3)
        dropdown=ttk.Combobox(pet.chat,values=('One','Two'))
        # Keep the real Tcl-only popdown but take a local grab. Posting the
        # native dropdown loses its global grab whenever Windows focus moves.
        popup=app.tk.call('ttk::combobox::PopdownWindow',dropdown)
        app.tk.call('grab','set',popup)
        try:
            pump(.1)
            assert str(app.tk.call('grab','current',app))==str(popup)
            resumed.set()
            deadline=time.monotonic()+3
            while not deferred.is_set() and time.monotonic()<deadline:pump(.05)
            errors.assert_not_called()
            assert deferred.is_set() and astra_pending
            assert memory.turns(memory.chat)==before
        finally:
            resumed.set()
            app.tk.call('grab','release',popup)
            dropdown.destroy()
        deadline=time.monotonic()+3
        while astra_pending and time.monotonic()<deadline:pump(.05)
        errors.assert_not_called()
        assert not astra_pending and last_reply=='Reply '+route
        saved=memory.turns(memory.chat)
        assert saved[:-1]==before and saved[-1]['en']==last_reply
print('PASS: background replies survive combobox grabs')

# Automatically research a subject named only in an older assistant reply.
stop();reset()
save_preferences(replace(prefs,web_mode=web_lookup.MEMORY_WEB))
with patch.dict(acknowledgments,{},clear=True),patch.object(messagebox,'askyesno',return_value=False) as ask, \
     patch.object(web_lookup,'run',return_value=(parts,[],1)) as search:
    for prefix in ('','/web '):
        for decision in ('proceed','confirm','hold','deny','clarify'):
            stop();reset()
            memory.save(memory.chat,'Processor options',dict(ja='比較',en='Core Ultra 7 265K'))
            for i in range(6):memory.save(memory.chat,'IDE '+str(i),dict(ja='開発',en='Rider'))
            ask.reset_mock();search.reset_mock()
            pet.entryvar.set(prefix+'Processor followup '+decision)
            submit(auto_sent=not prefix);idle()
            deadline=time.monotonic()+5
            while astra_pending and time.monotonic()<deadline:pump(.05)
            assert not astra_pending
            assert ask.call_count==int(decision=='confirm'),(prefix,decision,status['text'])
            if decision=='proceed':
                search.assert_called_once_with(engine.cli,'Core Ultra 7 265K performance in Rider',routing.LUNA,allowed=ANY)
            else:search.assert_not_called()
print('PASS: memory searches use recalled and recent context, honor explicit review and cancellation')
close()
