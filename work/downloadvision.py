from huggingface_hub import hf_hub_download
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
def get(pair):
    name,digest=pair
    p=Path(hf_hub_download('unsloth/Qwen3-VL-2B-Instruct-GGUF',name,local_dir='vision'))
    with p.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
    if actual!=digest:raise ValueError(f'SHA-256 mismatch for {name}')
    print('OK',name,flush=True)
with ThreadPoolExecutor(2) as ex:list(ex.map(get,[('Qwen3-VL-2B-Instruct-Q4_K_M.gguf','858fcf2a39dc73b26dd86592cb0a5f949b59d1edb365d1dea98e46b02e955e56'),('mmproj-F16.gguf','cd5a851d3928697fa1bd76d459d2cc409b6cf40c9d9682b2f5c8e7c6a9f9630f')]))
