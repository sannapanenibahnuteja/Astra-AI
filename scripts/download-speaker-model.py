"""Download the original pinned speaker model, with verified fallback and cache reuse."""
import hashlib
from http.client import HTTPException
import os
from pathlib import Path
import tempfile
import time
from urllib.request import Request, urlopen

NAME = '3dspeaker_speech_eres2net_sv_en_voxceleb_16k.onnx'
SHA256 = 'c59158379255ad66e161679cca6af8d52d51e389e3224ab7d7a7baae295c2db5'
SIZE = 26485263
URLS = (
    'https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/' + NAME,
    'https://huggingface.co/csukuangfj/speaker-embedding-models/resolve/8be2a75c9ed7a590538b268e46fbb65e1aa9d208/' + NAME + '?download=true',
)


def verified(path):
    if not path.is_file() or path.stat().st_size != SIZE:
        return False
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest() == SHA256


def download(root):
    root.mkdir(parents=True, exist_ok=True)
    target = root / NAME
    if verified(target):
        print('Using verified cached speaker model:', target)
        return target
    failures = []
    # Both URLs must provide exactly the original bytes; no trust-on-first-use.
    for url in URLS:
        host = url.split('/')[2]
        for attempt in range(2):
            temporary = None
            try:
                print(f'Downloading speaker model from {host} (attempt {attempt + 1}/2)...', flush=True)
                request = Request(url, headers={'User-Agent': 'Bob-model-installer/2', 'Accept-Encoding': 'identity', 'Cache-Control': 'no-cache'})
                digest = hashlib.sha256()
                total = 0
                with tempfile.NamedTemporaryFile(dir=root, prefix='speaker-', suffix='.tmp', delete=False) as out:
                    temporary = Path(out.name)
                    with urlopen(request, timeout=60) as response:
                        while True:
                            block = response.read(1024 * 1024)
                            if not block:
                                break
                            total += len(block)
                            if total > SIZE:
                                raise RuntimeError(f'File exceeded expected size {SIZE}')
                            digest.update(block)
                            out.write(block)
                actual = digest.hexdigest()
                if total != SIZE or actual != SHA256:
                    raise RuntimeError(f'Integrity mismatch: received {total} bytes, SHA-256 {actual}; expected {SIZE} bytes, SHA-256 {SHA256}')
                os.replace(temporary, target)
                print('Downloaded verified speaker model:', target)
                return target
            except (OSError, RuntimeError, ValueError, HTTPException) as exc:
                # Avoid printing redirect URLs or query credentials from HTTP errors.
                reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
                if getattr(exc, 'code', None) is not None:
                    reason += f' (HTTP {exc.code})'
                failures.append(f'{host}: {reason}')
                print(f'Speaker model attempt failed: {failures[-1]}', flush=True)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            if attempt == 0:
                time.sleep(1)
    raise RuntimeError('Speaker model could not be verified from either source. No replacement installed.\n' + '\n'.join(failures))


if __name__ == '__main__':
    download(Path(__file__).resolve().parents[1] / 'dist/models/speaker')
