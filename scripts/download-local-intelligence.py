"""Explicit build-time download and real local model smoke checks; no user audio or facts."""
import hashlib
import json
import shutil
import tarfile
import tempfile
from pathlib import Path
from urllib.request import Request,urlopen
import sys

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
models=root/'dist/models'
models.mkdir(parents=True,exist_ok=True)
NOMIC_SHA='5b395d5f27056e5fb64516a8256533bd52384b5a766c426a750b3d64375f1a41'
REV='679199c2575b5bfe93b06161d06cd7c16ebe4124'
KOKORO='kokoro-en-v0_19'


def digest(path):
    with path.open('rb') as file: return hashlib.file_digest(file,'sha256').hexdigest()


def download(url,target,maximum):
    req=Request(url,headers={'User-Agent':'Bob-local-model-setup'})
    total=0
    with urlopen(req,timeout=90) as response,target.open('wb') as out:
        if not response.url.startswith('https://'): raise RuntimeError('Insecure model download refused')
        while block:=response.read(1024*1024):
            total+=len(block)
            if total>maximum: raise RuntimeError('Model archive exceeded size limit')
            out.write(block)


def safe_extract(archive,destination):
    with tarfile.open(archive,'r:bz2') as tf:
        members=tf.getmembers()
        total=0
        for item in members:
            parts=Path(item.name.replace('\\','/')).parts
            if not parts or parts[0]!=KOKORO or '..' in parts or ':' in item.name or not (item.isfile() or item.isdir()):
                raise ValueError('Unexpected path or member in neural speech archive: '+item.name)
            total+=item.size
            if total>900_000_000 or len(members)>40000: raise ValueError('Neural speech archive too large')
        tf.extractall(destination,members=members,filter='data')


def setup():
    from huggingface_hub import hf_hub_download
    dest=models/'nomic-v1.5-q8';dest.mkdir(exist_ok=True)
    for filename in ('tokenizer.json','onnx/model_quantized.onnx','README.md'):
        target=dest/Path(filename).name
        if target.is_file() and (filename!='onnx/model_quantized.onnx' or digest(target)==NOMIC_SHA):continue
        path=Path(hf_hub_download('nomic-ai/nomic-embed-text-v1.5',filename=filename,revision=REV,token=False))
        if filename.endswith('.onnx') and digest(path)!=NOMIC_SHA:raise RuntimeError('Nomic model checksum mismatch')
        shutil.copy2(path,target)
    dest=models/KOKORO
    if not all((dest/f).is_file() for f in ('model.onnx','tokens.txt','voices.bin','LICENSE')) or not (dest/'espeak-ng-data').is_dir():
        # Fixed upstream release asset; verify upstream published digest if available.
        release='https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/tags/tts-models'
        name=KOKORO+'.tar.bz2'
        with tempfile.TemporaryDirectory(dir=models) as td:
            tmp=Path(td);archive=tmp/name
            print('Downloading official Kokoro archive (several hundred MB)...',flush=True)
            download('https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/'+name,archive,650_000_000)
            actual=digest(archive)
            print('Kokoro downloaded archive SHA256:',actual,flush=True)
            # A historical release may lack a published digest. This is TLS source provenance, not an independently pinned checksum.
            try:
                with urlopen(Request(release,headers={'User-Agent':'Bob-local-model-setup'}),timeout=15) as response:
                    data=json.load(response)
                expected=next((x.get('digest') for x in data.get('assets',[]) if x.get('name')==name),None)
            except Exception:expected=None
            if expected and expected!='sha256:'+actual: raise RuntimeError('Kokoro archive digest mismatch')
            if not expected: print('NOTE: upstream digest unavailable; archive from official HTTPS release only.',flush=True)
            safe_extract(archive,tmp)
            if dest.exists(): raise RuntimeError('Incomplete existing Kokoro folder; move it aside before rebuilding.')
            (tmp/KOKORO).rename(dest)
    from desktop.local_embedding import embed
    from desktop.local_speech import render
    import math
    q=embed('search_query: music');a=embed('search_document: playing music');b=embed('search_document: vegetables')
    if not all(len(v)==768 and abs(math.sqrt(sum(x*x for x in v))-1)<.01 for v in (q,a,b)):raise RuntimeError('Embedding smoke check failed')
    if sum(x*y for x,y in zip(q,a))<=sum(x*y for x,y in zip(q,b)):raise RuntimeError('Embedding semantic smoke check failed')
    if not render('Hi, I am Bob.', 'kokoro-george').startswith(b'RIFF'):raise RuntimeError('Neural speech smoke check failed')
    print('Local embedding and Kokoro inference passed. No account or microphone used.')


if __name__=='__main__':setup()
