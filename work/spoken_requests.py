"""Identify direct spoken requests in the user's message, never in prior context."""
import re

POLITE=r"(?:(?:(?:can|could|would|will) you|i (?:want|need) you to|i['’]d like you to)[, ]+)?(?:please[, ]+)?"
ASTRA=r'(?:/astra|hey[, ]+astra|(?:ask|use|switch to)[, ]+astra)'
WEB=r'(?:/web|search (?:online|(?:the )?(?:web|internet))|look (?:it |this |that )?up online|web search|google it)'
NEGATIVE=re.compile(r"""(?:\b(?:no|not|never|without|avoid|stop|instead of|how (?:do i|to)|should i|should we|do you|did you|why|if i|when i|whether to|want to|trying to)|n['’]t)(?:[, ]+(?:ever|please|just|actually|really|you|to))*[, ]*$""",re.I)
INTRO=re.compile(r"(?:^|[.?!,:;—–-]\s*|\b(?:and|then|so|now|just|also|okay|ok|actually|well|type t|go ahead and)\s+)$",re.I)
ASK=re.compile(r"(?:/|hey\b|please\b|(?:can|could|would|will) you\b|i\b)",re.I)

def pattern(action):
    return re.compile(r'(?<![\w/])'+POLITE+action+r'(?=$|[\s,.:;!?—–-])',re.I)
ASTRA_MARK=pattern(ASTRA)
WEB_MARK=pattern(WEB)

def extract(text,marker):
    text=text.strip()
    for m in marker.finditer(text):
        left,right=text[:m.start()],text[m.end():]
        if NEGATIVE.search(left) or re.search(r"\b(?:i|we|they|you|people|how|when|where|how can i|allowed to|supposed to|able to|like to|going to|used to|why not|(?:want|need) you to|wondering if|if)\s+$",left,re.I):continue
        if left.count('"')%2 or left.count('`')%2:continue
        # An apostrophe inside a word does not close a single-quoted example.
        if left.endswith("'") or left.rfind('“')>left.rfind('”'):continue
        if re.search(r"‘(?:[^’]|(?<=\w)’(?=\w))*\Z",left):continue
        # Bare imperatives need a clause boundary or a clear trailing instruction.
        if left and not (INTRO.search(left) or ASK.match(m.group())):
            if not (re.search(r'\b(?:this|it|that|problem|issue|error|question|here|one)\s+$',left,re.I)
                    or re.fullmatch(r'(?:\s+(?:please|for this|for that|for me))?[.!? ]*',right,re.I)):continue
        if re.match(r"\s+(?:means?|is (?:a|the) (?:command|phrase)|as a (?:phrase|word))\b",right,re.I):continue
        left=re.sub(r'\b(?:and|so|then|also|just|now|actually|go ahead and)\s+$','',left,flags=re.I).rstrip(' ,;:—–-')
        if re.fullmatch(r'(?:okay|ok|well|hey|hi|type t|please)[,.!? ]*',left,re.I):left=''
        right=right.lstrip(' ,.:;!?—–-')
        right=re.sub(r'^(?:for (?:this|that)(?: one)?|for me|please)(?=$|[,.:;!?])[,.:;!? ]*','',right,flags=re.I)
        if marker is WEB_MARK:right=re.sub(r'^for\s+','',right,flags=re.I)
        else:right=re.sub(r'^(?:to|and)\s+','',right,flags=re.I)
        if left and not right:left=left.rstrip('.')
        if left and right and left[-1] not in '.?!':left+='.'
        if left and right:right=right[0].upper()+right[1:]
        return ' '.join(p for p in (left,right) if p)
    return None
