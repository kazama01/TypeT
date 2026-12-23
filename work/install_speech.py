from pathlib import Path
import urllib.request,hashlib,shutil
root=Path('speech-small.en');root.mkdir(exist_ok=True)
for name,size in [('config.json',2657),('tokenizer.json',2128466),('vocabulary.txt',422309),('model.bin',483545366)]:
    path=root/name
    tmp=path.with_suffix('.partial')
    if not path.exists():
        with urllib.request.urlopen('https://huggingface.co/Systran/faster-whisper-small.en/resolve/d1d751a5f8271d482d14ca55d9e2deeebbae577f/'+name,timeout=90) as r,tmp.open('wb') as out:shutil.copyfileobj(r,out,1024*1024)
    else:tmp=path
    actual=tmp.stat().st_size
    if actual!=size:raise ValueError(f'Size mismatch for {name}: expected {size} bytes, got {actual}')
    if name=='model.bin':
        with tmp.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
        if digest!='62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a':
            raise ValueError(f'SHA-256 mismatch for {name}')
    if tmp!=path:tmp.replace(path)
    print('Verified',name,flush=True)
