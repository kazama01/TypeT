"""Offline contract checks for AI decisions. No model calls or desktop access."""
from functools import partial
from unittest.mock import Mock,patch
import actions,routing,web_lookup
from action_policy import (Decision, RequestGrant, RouteGrant, ScreenGrant, configured, required_settings,
                           model_decision, route_payload)
from spoken_requests import DECISIONS

def reject(fn,*args,**kwargs):
    try:fn(*args,**kwargs)
    except ValueError:return
    raise AssertionError('Invalid response accepted')

def proposal(name,argument,text,**options):
    return dict(dict(action=name,argument=argument,intent='direct',evidence=text,
                     decision='proceed',reference=None),**options)

def approved(name,original,proposed,resolved,mode,**kwargs):
    return route_payload(name,original,proposed,resolved,mode,decision='proceed',**kwargs)

web_payload=partial(approved,'web')
for tool in (routing.COMMAND_TOOL,routing.SCREEN_TOOL,routing.SHORTCUT_TOOL,routing.SEARCH_TOOL,routing.TOPIC_TOOL):
    schema=tool['parameters']
    assert tool['strict'] and not schema['additionalProperties']
    assert set(schema['required'])==set(schema['properties'])
    if 'decision' in schema['properties']:
        assert tuple(schema['properties']['decision']['enum'])==DECISIONS
for invalid in (None,'',False,'yes','approve',1,[],{}):
    reject(model_decision,invalid)
for name in ('look','save','open','handoff','note','click','volume','find','copy','type'):
    required=required_settings(name)
    if name=='handoff':assert set(required)=={'open','copy'}
    for key in required:
        for setting,expected in [('Automatic',Decision.ALLOW),('Ask first',Decision.ASK),
                                 ('Blocked',Decision.BLOCK),(None,Decision.BLOCK)]:
            permissions=dict.fromkeys(required,'Automatic')
            permissions[key]=setting
            assert configured(required,permissions) is expected
print('PASS: schema, explicit settings and independent capabilities')

# The model selects what an utterance means. The exact same words must
# honor a different structured decision without an English phrase veto.
samples={key:example for key,(_,_,example) in actions.ACTIONS.items()}
samples.update(handoff='Ask Skydive to check the layout',web='Search online for Unity',astra='Have Astra check Unity')
values={'open':'rider','volume':'down','find':'PlayerController','note':'buy milk',
        'type':'hello','handoff':'check the layout','web':'Unity','astra':'Unity'}
for name,text in samples.items():
    if name=='look':continue
    arg=values.get(name,'')
    for decision in DECISIONS:
        command=proposal(name,arg,text,decision=decision)
        operation,choice=actions.interpret(command,text)
        assert operation==(name,arg)
        expected=model_decision(decision)
        if expected is Decision.ALLOW and name in actions.ROUTES:expected=Decision.ASK
        assert choice is expected,(name,text,choice)
    assert actions.interpret(proposal(name,arg,text),'Maybe later. '+text)[1] is not Decision.ALLOW
    assert actions.interpret(proposal(name,arg,text,intent='implied'),text)[1] is not Decision.ALLOW
    for bad in (dict(evidence='earlier private message'),dict(intent='maybe'),dict(decision=True),dict(extra=1)):
        reject(actions.interpret,proposal(name,arg,text,**bad),text)
    cmd=proposal(name,arg,text)
    for k in cmd:reject(actions.interpret,{key:v for key,v in cmd.items() if key!=k},text)
    if name in actions.LIMITS:
        reject(actions.interpret,proposal(name,arg+' changed',text),text)
        assert actions.shortcut('/'+name+' '+arg)==(name,arg)
for text in ('Read my screen. Don’t take or save screenshots.',
             'Do not take, save, or send the photo.', 'I withdraw consent.',
             'Look at my screen, but keep it on this laptop.', '画面を送らないでください。'):
    for refusal in ('hold','deny','clarify'):
        assert actions.interpret(proposal('save','',text,decision=refusal),text)[1] is Decision.BLOCK
        request=dict(processing='local_only',allow_upload=False,decision=refusal)
        assert routing.screen_processing(request)=='local_only'
        assert model_decision(request['decision']) is Decision.BLOCK
for bad in (dict(processing='cloud',allow_upload=True),dict(processing='local_only',decision='deny',allow_upload=True),
            dict(processing='cloud',decision='yes',allow_upload=True),True):
    reject(routing.screen_processing,bad)
print('PASS: commands and screen handling honor structured consent and reject malformed input')

for name in actions.ROUTES:
    for mode in web_lookup.MODES:
        for topic in ('Before Sunrise','stop motion animation','wait times at Heathrow','C++ if statements',
                      'What is approval?','Windows “no internet access” error','承認を待つとは',
                      'Wait for my approval','Please ask me first','Only after I confirm'):
            original='/'+name+' '+topic
            for decision in DECISIONS:
                result=route_payload(name,original,topic,topic,mode,decision=decision,manual_shortcut=True)
                blocked=(decision in ('deny','hold','clarify') or (name=='web' and mode=='Blocked'))
                auto=name=='web' and mode==web_lookup.MEMORY_WEB and decision=='proceed'
                assert result is (Decision.BLOCK if blocked else Decision.ALLOW if auto else Decision.ASK),(topic,mode,decision)
        original='/'+name+' Unity'
        for manual in (True,False):
            for decision in DECISIONS:
                choice=route_payload(name,original,'Unity','Unity',mode,decision=decision,manual_shortcut=manual)
                can_skip=manual and decision=='proceed' and (name!='web' or mode in ('Keyword only','Automatic'))
                if name=='web' and mode==web_lookup.MEMORY_WEB:can_skip=decision=='proceed'
                assert (choice is Decision.ALLOW)==can_skip
        for target in actions.ROUTES:
            for proposed,resolved in [('Unity','Unity'),('different','Unity'),('Unity','different')]:
                choice=approved(target,original,proposed,resolved,mode,manual_shortcut=True)
                if choice is Decision.ALLOW:assert target==name and proposed==resolved=='Unity'
        query='What is the latest web version?'
        inferred=proposal('web',query,query,intent='implied')
        if mode==web_lookup.MEMORY_WEB:
            topic='Core Ultra 7 265K latest price'
            cmd=proposal('web',topic,query,intent='implied')
            assert actions.interpret(cmd,query,web_mode=mode)==(('web',topic),Decision.ALLOW)
            assert web_payload(query,topic,topic,mode) is Decision.ALLOW
            reject(actions.interpret,dict(cmd,evidence='latest'),query,web_mode=mode)
            reject(actions.interpret,dict(cmd,argument=''),query,web_mode=mode)
            reject(actions.interpret,dict(cmd,action='astra'),query,web_mode=mode)
            continue
        assert actions.interpret(inferred,query,web_mode=mode)[1] is (
            Decision.ASK if mode in ('Automatic','Ask first') else Decision.BLOCK)
        reject(actions.interpret,proposal('web','',query),query,web_mode=mode)
        reject(actions.interpret,proposal('web','previous private query',query),query,web_mode=mode)
for original,topic in [('What changed? Search online. My number is 123456.','What changed?'),
                       ('My email is private. Search online for Unity','Unity'),
                       ('Unity 6 の公式情報を調べてください','Unity 6')]:
    assert actions.interpret(proposal('web',topic,original),original)==(('web',topic),Decision.ASK)
    assert approved('web',original,topic,topic,'Keyword only',manual_shortcut=True) is Decision.ASK
grant=RouteGrant('web','Unity',lambda:True)
assert grant.permits('web','Unity') and not grant.permits('astra','Unity') and not grant.permits('web','rider')
print('PASS: review is bound to the final payload and one destination')

previous='Tell me about Unity 6.'
def reference(span,**options):
    return dict(dict(span=span,occurrence=1,topic='Unity 6',possessive=False),**options)
for query in ('Will it rain in Tokyo tomorrow?','What time is it?','Is it safe to update Rider?',
              'What is “it” called in Japanese?', 'Unity and its price','Does it snow in Osaka?'):
    for context in (None,previous):
        assert web_lookup.standalone(query,context,None)==query
for query,ref,expected in [
        ('its price',reference('its',possessive=True),"Unity 6's price"),
        ('Is it worth it?',reference('it'),'Is Unity 6 worth it?'),
        ('Does it support “it”?',reference('it'),'Does Unity 6 support “it”?'),
        ('Compare it with it.',reference('it',occurrence=2),'Compare it with Unity 6.'),
        ('それの発売日は？',reference('それ'),'Unity 6の発売日は？')]:
    assert web_lookup.standalone(query,previous,ref)==expected
    assert web_lookup.standalone(query,None,ref) is None
    assert web_lookup.standalone(query,'A different subject',ref) is None
    assert actions.interpret(proposal('web',query,query,reference=ref),query)[1] is Decision.ASK
    assert web_payload('/web '+query,query,expected,'Automatic',manual_shortcut=True) is Decision.ASK
for bad in ({},True,reference(''),reference('missing'),reference('it',occurrence=True),reference('it',occurrence=0),
            reference('it',occurrence=2),reference('it',possessive='yes'),reference('it',topic=1)):
    reject(web_lookup.standalone,'How much is it?',previous,bad)
    reject(actions.interpret,proposal('web','it','Search for it',reference=bad),'Search for it')
reject(web_lookup.standalone,'with Unity',previous,reference('it'))
assert web_lookup.standalone('it',previous,reference('it',topic='secret')) is None
assert web_lookup.standalone('it '+'x'*897,previous,reference('it')) is None
for name in ('astra','type'):
    reject(actions.interpret,proposal(name,'it','send it',reference=reference('it')),'send it')
print('PASS: standalone text and verbatim single-span substitution with immediate prior user data')

# Both the permission and chat must still be valid after frame validation.
for revoked in ('active','chat'):
    state={'active':True,'chat':True}
    def check_frame():
        state[revoked]=False
        return True
    grant=ScreenGrant(lambda:state['active'],check_frame,chat_available=lambda:state['chat'])
    with patch.object(routing,'_http_grant') as binding:
        binding.get.return_value=grant
        try:routing._before_send(None)
        except routing.ScreenCancelled:pass
        else:raise AssertionError('Revoked screen grant reached HTTP during '+revoked+' change')
    assert not state[revoked]
print('PASS: screen permission and chat existence rechecked after frame validation')

# A tool-free classification cannot choose the backend, rewrite the query, or
# supply a topic before a successful second request. Missing output fails closed.
with patch.object(routing,'deliver') as classify:
    for bad in (None,{},dict(decision='proceed'),dict(decision='approve',reference=None),
                dict(decision='proceed',reference=reference('it')),dict(decision='proceed',reference=None,action='astra')):
        classify.return_value=(bad,'test')
        reject(routing.classify_shortcut,'codex','web','it',False,grant=None)
    classify.return_value=(dict(decision='proceed',reference=reference('it',topic='')),'test')
    reject(routing.classify_shortcut,'codex','astra','it',False,grant=None)
    assert routing.classify_shortcut('codex','web','it',False,grant=None)['reference']['span']=='it'
    assert classify.call_args.kwargs['classification'][0] is routing.SHORTCUT_TOOL
    assert classify.call_args.args[2] is None
    classify.return_value=(dict(topic='Unity 6'),'test')
    classify.reset_mock()
    for missing in (None,lambda:True,RequestGrant(lambda:True)):
        try:routing.resolve_reference('codex','it',previous,False,grant=missing)
        except routing.RequestCancelled:pass
        else:raise AssertionError('Unverified previous turn accepted')
    classify.assert_not_called()
    verified=RequestGrant(lambda:True,chat_available=lambda:True)
    assert routing.resolve_reference('codex','it',previous,False,grant=verified)=='Unity 6'
    assert classify.call_args.kwargs['grant'] is verified
with patch.object(routing,'configured_key') as key:
    deleted=RequestGrant(lambda:True,chat_available=lambda:False)
    try:routing.resolve_reference('codex','it',previous,False,grant=deleted)
    except routing.RequestCancelled:pass
    else:raise AssertionError('Deleted chat accepted')
    key.assert_not_called()
print('PASS: isolated desktop shortcut decisions')

# Exercise the *leading* command with no other reason to prompt. A new
# separator need not be known to the extractor to be ineligible for consent.
import string
separators=[*string.punctuation,'//','||','=>','🔒','→','※','─','、','\u200b','\u202e','\u2063','\u00a0','\t','\n']
for mode in ('Keyword only','Automatic','Ask first'):
    for separator in separators:
        for gap in (' '+separator+' ',separator*2):
            payload='Unity'+gap+'My reference number is 123456.'
            for prefix in ('/web ','Search online for ','Please search the web for '):
                original=prefix+payload
                assert web_payload(original,payload,payload,mode,manual_shortcut=True) is Decision.ASK,(mode,original)
                assert web_payload(original,'Unity','Unity',mode,manual_shortcut=True) is Decision.ASK,(mode,original)
            current='What is the latest '+payload
            assert web_payload(current,current,current,mode) is Decision.ASK
print('PASS: unknown separators never authorize appended text or a selected slice')

# Simulate revoking consent after the search worker starts but before stdin.
allowed=Mock(return_value=True)
chat_check=Mock(return_value=True)
def delayed_cli(command,*,check,before_input=None,**options):
    check()
    chat_check.assert_not_called()
    if 'login' in command:return Mock(returncode=0,stdout=b'Logged in using ChatGPT')
    assert b'synthetic query' in options['input'] and callable(before_input)
    before_input()
    chat_check.assert_called_once_with()
    for _ in range(5):check()
    chat_check.assert_called_once_with()
    allowed.return_value=False
    before_input()
    raise AssertionError('Revoked web query reached stdin')

with patch.object(web_lookup,'run_cli',delayed_cli),patch.object(web_lookup,'codex_env',return_value={}):
    grant=RequestGrant(allowed,chat_available=chat_check)
    try:web_lookup.run('codex','synthetic query','model',allowed=grant)
    except web_lookup.WebCancelled:assert not allowed.return_value
    else:raise AssertionError('Expected web search cancellation')
print('PASS: web authorization checked at the CLI input handoff')
