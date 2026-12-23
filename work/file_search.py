"""Isolated filename enumeration for Type T. Only JSON crosses the pipes."""
import json,os,sys,time
from pathlib import Path

def matches(term,roots,end):
    skip={'node_modules','library','obj','temp','__pycache__','appdata','packages'}
    found=[]
    term=term.casefold()
    for root in roots:
        if time.monotonic()>=end:return found,True
        for base,dirs,names in os.walk(root):
            if time.monotonic()>=end:return found,True
            dirs[:]=[d for d in dirs if not d.startswith('.') and d.casefold() not in skip
                     and not (Path(base)/d).is_junction() and not (Path(base)/d).is_symlink()]
            for name in names:
                if time.monotonic()>=end:return found,True
                if not name.startswith('.') and term in name.casefold():
                    found.append(os.path.join(base,name))
                    if len(found)>=40:return found,True
    return found,False

if __name__=='__main__':
    result=matches(*json.load(sys.stdin.buffer))
    sys.stdout.buffer.write(json.dumps(result).encode('ascii'))
