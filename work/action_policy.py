"""Local authorization for model proposals. No model, UI, network or desktop access.

Recognition stays with the model. These checks can only restrict a proposed
operation. ALLOW still requires the user's configured permission at dispatch.
"""
from dataclasses import dataclass,field
from enum import Enum,auto
from typing import Callable
import re
from spoken_requests import DECISIONS

MESSAGE_LIMIT=900
MEMORY_WEB='No privacy'
WEB_MODES=('Keyword only','Ask first','Automatic',MEMORY_WEB)
ROUTES=('astra','web')

class Decision(Enum):
    BLOCK=auto()
    ASK=auto()
    ALLOW=auto()

@dataclass(frozen=True)
class Instruction:
    """User input only. Never build consent from a model-selected excerpt."""
    original:str
    shortcut:str|None
    content:str

    @classmethod
    def parse(cls,text):
        original=text.strip()
        fields=original.split(maxsplit=1)
        if fields and fields[0].startswith('/'):
            return cls(original,fields[0][1:].casefold(),fields[1] if len(fields)>1 else '')
        return cls(original,None,original)

def required_settings(name):
    """The same settings must be checked at approval and at execution."""
    return ('open','copy') if name=='handoff' else (name,)

def configured(required,permissions):
    """A user's settings may further restrict any proposal, never promote it."""
    modes={permissions.get(key) for key in required}
    if not modes or not modes.issubset({'Automatic','Ask first'}):return Decision.BLOCK
    return Decision.ASK if 'Ask first' in modes else Decision.ALLOW

def direct_click(text):
    """Pre-pin likely targets before the pointer can move. Never authorize a click."""
    return text.strip().casefold()=='/click' or bool(re.fullmatch(
        r'(?:(?:can|could|would|will) you[ ,]+)?(?:please[ ,]+)?'
        r'click (?:that button|this button|here|there|at (?:the |my )?(?:pointer|cursor))'
        r'(?:[ ,]+please)?[.!]?',text.strip(),re.I))

def model_decision(value):
    """Apply the AI's interpretation without reclassifying prose."""
    if value not in DECISIONS:raise ValueError('Missing decision')
    if value=='proceed':return Decision.ALLOW
    if value=='confirm':return Decision.ASK
    return Decision.BLOCK

def route_payload(name,original,proposed,resolved,mode,*,decision,manual_shortcut=False):
    """Bind review to the destination and exact final text, including substitutions."""
    result=model_decision(decision)
    if result is Decision.BLOCK or name not in ROUTES:return Decision.BLOCK
    if name=='web' and mode not in WEB_MODES:return Decision.BLOCK
    if not resolved or len(resolved)>MESSAGE_LIMIT:return Decision.BLOCK
    if result is Decision.ASK or (name=='web' and mode=='Ask first'):return Decision.ASK
    instruction=Instruction.parse(original)
    if name=='web' and mode==MEMORY_WEB:
        if instruction.shortcut not in (None,'web') or proposed!=resolved:return Decision.BLOCK
        return Decision.ALLOW
    # Other modes require review except for a literal manual shortcut.
    if (manual_shortcut and instruction.shortcut==name and instruction.content==proposed==resolved
            and re.fullmatch(r'[a-zA-Z0-9]+(?:\.[a-zA-Z0-9]+)*',resolved)
            and instruction.original==f'/{name} {resolved}'):
        return Decision.ALLOW
    return Decision.ASK

@dataclass(frozen=True)
class RoutePlan:
    """A model interpretation. Never a grant to contact the destination."""
    name:str
    proposed:str
    resolved:str
    decision:str
    manual:bool=False

@dataclass(frozen=True)
class RouteGrant:
    """A grant for one resolved question on exactly one backend."""
    route:str
    payload:str
    active:Callable[[],bool]

    def permits(self,route,payload):
        return self.route==route and self.payload==payload and self.active()

@dataclass(frozen=True)
class RequestGrant:
    """Poll revocation cheaply. Check the original conversation at every send."""
    active:Callable[[],bool]
    chat_available:Callable[[],bool]|None=field(default=None,kw_only=True)

    def __call__(self):
        if not self.active():return False
        return self.chat_available is None or (self.chat_available() and self.active())

    def with_screen(self,approval):
        return ScreenGrant(lambda:self.active() and approval.active(),approval.fresh,
                           chat_available=self.chat_available)

@dataclass(frozen=True)
class ScreenGrant(RequestGrant):
    fresh:Callable[[],bool]|None=None

    def __call__(self):
        if not super().__call__():return False
        # The chat or grant can be revoked while the frame is checked.
        return self.fresh is None or (self.fresh() and super().__call__())

    def for_summary(self):
        # Summaries still send chat history, but no longer send the observation.
        return ScreenGrant(self.active,chat_available=self.chat_available)

def ongoing(grant):
    """Ongoing work polls revocation without reading the database."""
    return grant.active if isinstance(grant,RequestGrant) else grant
