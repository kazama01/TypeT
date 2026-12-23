"""Local authorization for model proposals. No model, UI, network or desktop access.

Recognition stays with the model. These checks can only restrict a proposed
operation. ALLOW still requires the user's configured permission at dispatch.
"""
from enum import Enum,auto
import re

class Decision(Enum):
    BLOCK=auto()
    ASK=auto()
    ALLOW=auto()

# Positive, whole-instruction checks for skipping the extra dialog. No search
# for a command inside a larger utterance. Unknown language defaults to ASK.
_DIRECT={
    'open':r'(?:open|launch|start|run|bring up|pull up) {target}',
    'save':r'(?:take|grab|save|capture|snap|keep) (?:a |the |this |my )?(?:screen ?shot|snapshot|screen capture)|capture (?:my |the |this )?(?:screen|desktop|display)',
    'copy':r'copy (?:that|it|(?:the |your )?(?:last |previous )?(?:answer|reply|response))(?: to (?:my |the )?clipboard)?',
    'click':r'click (?:that button|this button|here|there|at (?:the |my )?(?:pointer|cursor))',
    'volume':r'(?:turn |set )?(?:(?:the |my )?(?:volume|sound|audio) {target}|{target} (?:the |my )?(?:volume|sound|audio))',
    'look':r'(?:look at|read|inspect|check|analy[sz]e|see) (?:my |the |this )?(?:screen|monitor|desktop|display)',
    'note':r'(?:(?:add|save|make|take) a note|jot (?:this |it )?down|write this down)',
    'type':r'(?:type|write|insert|enter) (?:in|into) notepad',
    'find':r'(?:search (?:my )?files for|find (?:my )?files? (?:named|called))',
    'handoff':r'(?:(?:ask|tell) sky ?dive to|(?:pass|send) (?:this )?to sky ?dive)',
}
_POLITE=r'(?:(?:can|could|would|will) you[ ,]+)?(?:please[ ,]+)?'
# Free-form fields may themselves contain qualifications. A warning can
# require extra consent, but the absence of a warning never proves a command.
_QUALIFIED=re.compile(r"\b(?:never|avoid|not|unless|instead of|if|without|no|dont|stop|"
                      r"before|permission|ask me|until|but)\b|n['’]t\b",re.I)

def _direct(pattern,text):
    return bool(re.fullmatch(_POLITE+'(?:'+pattern+r')(?:[ ,]+please)?[.!]?',text.strip(),re.I))

def _literal(name,arg,text):
    # Only the exact, complete value in its argument slot is preauthorized.
    # Never strip, case-fold or execute a model-selected slice of a payload.
    if not arg or arg!=arg.strip() or _QUALIFIED.search(arg) or re.search(r'[.!?](?:\s|$)|[;\r\n]',arg):
        return False
    # Extract the slot from the user's instruction independently of what
    # the model supplied. Punctuation or a trailing "please" may be data.
    match=re.fullmatch(_POLITE+_DIRECT[name]+r'(?:[,:] *| +)(.+)',text.strip(),re.I)
    if not match and name=='type':
        match=re.fullmatch(_POLITE+r'(?:write|put|type) (?:the words )?(.+) (?:in|into) notepad',text.strip(),re.I)
    return bool(match and match[1]==arg)

def _route(name,text,web_mode):
    from spoken_requests import extract,ASTRA_MARK,WEB_MARK
    if _QUALIFIED.search(text):return Decision.ASK
    if name=='web':
        import web_lookup
        if web_lookup.REFUSAL.search(text):return Decision.BLOCK
        if web_mode in ('Automatic','Ask first') and web_lookup.CURRENT.search(text):
            return Decision.ALLOW
    marker=WEB_MARK if name=='web' else ASTRA_MARK
    return Decision.ALLOW if extract(text,marker) is not None else Decision.ASK

def command(name,arg,text,evidence,intent,aliases,web_mode):
    """Decide whether the app can rely on this turn without another prompt."""
    if name=='save' and _privacy_refusal(text):return Decision.BLOCK
    if intent!='direct':return Decision.ASK
    if name in ('web','astra'):return _route(name,text,web_mode)
    if name not in _DIRECT:return Decision.ASK
    # The quoted span must prove the same thing as the original. This
    # prevents dropping a question, condition, second sentence or payload.
    if name in ('note','type','find','handoff'):
        proven=_literal(name,arg,text) and _literal(name,arg,evidence)
    else:
        pattern=_DIRECT[name]
        if name=='open':
            targets=[arg,*[alias for alias,key in aliases.items() if key==arg]]
            pattern=pattern.format(target='(?:'+'|'.join(map(re.escape,targets))+')')
        elif name=='volume':
            pattern=pattern.format(target=re.escape(arg))
        proven=_direct(pattern,text) and _direct(pattern,evidence)
    return Decision.ALLOW if proven else Decision.ASK

def _privacy_refusal(message):
    """Check the user's original wording before any screen data leaves the PC."""
    words=re.sub(r"[\W_]+"," ",re.sub(r"['’]","",message.casefold())).strip()
    words=re.sub(r'\bscreen (shot|shots)\b',r'screen\1',words)
    # Normalize contractions before checking either a directive or a passive
    # restriction ("make sure it isn't uploaded"). Also handle speech spacing.
    words=re.sub(r'\b(is|are|was|were|has|have|had|does|did|would|could|might|need|should|must|do|ca|wo|sha)n ?t\b',
                 r'\1 not',words)
    # Hyphens and speech pauses normalize to spaces. A location restriction
    # may precede or follow the device, independent of the requested action.
    limit=r'(?:only|solely|exclusively|strictly|entirely|fully|wholly|completely|purely|just)'
    local=rf'(?:(?:the|my|our|a|{limit}) ){{0,3}}local(?: (?:vision|processing|ocr|model))?'
    if re.search(rf'\b(?:off ?line|locally|on device|(?:use|using) {local})\b',words):
        return True
    device=r'(?:my |this |the |our )?(?:own |local )?(?:pc|computer|device|machine|laptop|desktop|workstation)'
    on_device=rf'(?:on|within|inside) {device}'
    location=rf'(?:{on_device}|{local})'
    # Apply both the place of processing and where the data must stay,
    # regardless of whether the request uses an imperative or a statement.
    processing=(r'(?:process(?:ing|ed)?|analy[sz](?:e|ed|ing)|run ocr|'
                r'(?:do|handle|run|perform) (?:it|this|that|everything|all|the analysis|the processing))')
    if re.search(rf'\b{processing} (?:\w+ ){{0,4}}{on_device}\b',words):
        return True
    if re.search(rf'\b(?:keep|kept|stays?|remains?) (?:\w+ ){{0,4}}(?:{on_device}|private|local|here)\b',words):
        return True
    if re.search(rf'\b(?:{limit} {location}|{location} {limit}|{location} (?:and )?nowhere else|'
                 rf'{limit} (?:run|use|read) (?:\w+ ){{0,4}}{on_device})\b',words):
        return True
    # Withholding consent does not require an imperative or a named service.
    # Leave ordinary observations ("I don't understand this error") alone.
    if re.search(r'\b(?:i|we) (?:\w+ ){0,3}(?:not|never) (?:\w+ ){0,2}'
                 r'(?:(?:want|wish) (?:the |my |our |any )?(?:this|that|it|anything|image|screen|data|information|pictures?)|'
                 r'consent|authorize|authorise|allow|permit|approve|'
                 r'give (?:you )?(?:permission|consent))\b',words):
        return True
    # A read-only request can prohibit changes while still allowing inspection.
    if re.search(r'\b(?:dont|don t|not|never|avoid|without|refrain from) (?:ever )?'
                 r'(?:look|see|read|access|record|view|inspect|process|analy[sz]e|save|store)\b',words):
        return True
    # Crossing the device boundary can be described without "upload" or
    # "share", e.g. "nothing goes beyond this PC" or "not off my laptop".
    if (re.search(rf'\b(?:outside(?: of)?|beyond|off(?: of)?|out of|away from) {device}\b',words)
            and re.search(r'\b(?:no|not|never|nothing|without|avoid|stop|prevent|keep|forbid|prohibit)\b',words)):
        return True
    # Bind a refusal to the following transfer or destination. A server,
    # website or upload mentioned before "is not responding" is diagnostic.
    refusal=r'(?:off|out of|away from|nowhere|no|not|never|nothing|without|avoid|skip|stop|disable|refuse|refrain|cannot|forbid|prohibit|prevent|don t)'
    # Include disclosure to recipients even when neither "upload" nor a
    # particular provider is mentioned. "Don't give me advice" is unrelated.
    disclosure=(r'(?:disclos(?:e|ed|ing|ure)|reveal(?:ed|ing)?|distribut(?:e|ed|ing|ion)|'
                r'(?:giv(?:e|en|ing)|show(?:n|ing)?|pass(?:ed|ing)?|hand(?:ed|ing)?) '
                r'(?:\w+ ){0,4}(?:it|this|images?|pictures?|screens?|screenshots?|contents?|data|access|copies|copy))')
    # Classify the object of acquisition, separately from transferring it.
    acquisition=(r'(?:tak(?:e|en|ing)|mak(?:e|ing)|grab(?:bing)?|snap(?:ping)?|sav(?:e|ing)) '
                 r'(?:\w+ ){0,3}(?:photos?|photographs?|pictures?|images?|snapshots?|screenshots?|screen capture)')
    transfer=(rf'(?:{acquisition}|{disclosure}|send(?:ing)?|sent|uploads?|uploading|uploaded|shar(?:e|ed|ing)|transmit(?:ting|ted)?|'
              r'transfer(?:ring|red)?|pass(?:ing)? (?:it|this|the image) along|put (?:it|this|the image) anywhere|'
              r'forward(?:ing|ed)?|post(?:ing|ed)?|publish(?:ing|ed)?|leaves?|leaving|captur(?:e|ing)|screenshots?)')
    destination=(r'(?:cloud|on ?line|web|websites?|www|internet|net|public(?:ly)?|third part(?:y|ies)|'
                 r'(?:chat ?)?gpt|open ?ai|api|social media|data centers?|networks?|platforms?|storage|'
                 r'servers?|(?:other|external|online|outside|third party) services?|'
                 r'the wire|external(?:ly)?|remote(?:ly)?)')
    # A destination alone says nothing about consent ("can't connect to the
    # internet"). Restrict destination matching to explicit boundary phrases.
    boundary=(rf'{refusal} (?:put(?:ting)? (?:it|this|the image) )?'
              rf'(?:(?:using|via|on|over|through|to|the|a|any|other) ){{0,5}}{destination}')
    return bool(re.search(rf'\b{refusal} (?:(?!but |because |why )\w+ ){{0,8}}{transfer}\b',words)
                or re.search(rf'\b{boundary}\b',words)
                or re.search(rf'\b(?:{transfer}|{destination}(?: processing)?) (?:is |are )?(?:forbidden|prohibited|not allowed|disabled|off limits)\b',words))

def screen(text,*,preview=False):
    """Apply the same privacy veto to fresh captures, previews and OCR."""
    if _privacy_refusal(text):return Decision.BLOCK
    if not text.strip():return Decision.ALLOW  # Explicit /look or preview button.
    if _direct(_DIRECT['look'],text):return Decision.ALLOW
    # Sending a preview is explicit approval of that image only. Any
    # qualification requires a separate decision, even on an attached image.
    if preview and not _QUALIFIED.search(text) and not re.search(r'\b(?:only|private|ask)\b',text,re.I):
        return Decision.ALLOW
    return Decision.ASK
