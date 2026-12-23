import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from huggingface_hub import hf_hub_download

ASSETS = {
    'Qwen3-VL-2B-Instruct-Q4_K_M.gguf': '858fcf2a39dc73b26dd86592cb0a5f949b59d1edb365d1dea98e46b02e955e56',
    'mmproj-F16.gguf': 'cd5a851d3928697fa1bd76d459d2cc409b6cf40c9d9682b2f5c8e7c6a9f9630f',
}


def verified(path, digest):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == digest


def install():
    root = Path('vision')
    root.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=root) as staging:
        def get(name):
            target = root / name
            if target.is_file() and verified(target, ASSETS[name]):
                return target
            hf_hub_download('unsloth/Qwen3-VL-2B-Instruct-GGUF', name, local_dir=staging)
            source = Path(staging, name)
            if not verified(source, ASSETS[name]):
                raise ValueError(f'SHA-256 mismatch for {name}')
            return source

        # Wait for both checks before replacing either file used by the viewer.
        with ThreadPoolExecutor(2) as pool:
            files = list(pool.map(get, ASSETS))
        for source in files:
            target = root / source.name
            if source != target:
                source.replace(target)
            print('OK', target.name, flush=True)


if __name__ == '__main__':
    install()
